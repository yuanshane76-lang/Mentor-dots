"""Read narrow learning snapshots without copying another course's transcript."""
from dataclasses import asdict
import json
import os

from .contracts import Capability, Claim, Concept, Intent
from .mapping import CAPABILITIES, candidates, contains, node_candidates, node_sources, normalized
from .policy import active_source, finish_condition, goal_preset, goal_text, PASS, PRESETS, recent_enough
from .store import Store, fingerprint, payload


def _finish_mode(value, enabled):
    return enabled and os.getenv(value) != "0"


def _node_context(graph):
    return " ".join(" ".join(n.get("label", "") for n in graph.get("nodes", ())[:300])[:2000].split())


def _intent(store, course, room, material, override):
    saved, session, revision, finished, use_default, saved_preset, session_preset = store.intent_record(course)
    profile = room.get("learning", {}).get("profile", {})
    if override:
        change, requested = override
        if change == "session":
            session, finished, use_default = requested, False, False
            session_preset = ""
        elif change == "course":
            saved, session, finished, use_default = requested, "", False, False
            saved_preset = session_preset = ""
        elif change in ("default", "restore"):
            session, finished, use_default = "", False, change == "default"
            session_preset = ""
        elif change in ("finish", "resume"):
            finished = change == "finish"
    if session or session_preset:
        mode, detail, selection = "session", session, session_preset
    elif not use_default and (saved or saved_preset or profile.get("goal") or room.get("scope")):
        mode = "course"
        detail = saved if saved or saved_preset else profile.get("goal") or room["scope"]
        selection = saved_preset
    else:
        mode = "material"
        detail = material.get("custom") or material.get("goal_detail", "")
        selection = material.get("goal", "") if material.get("goal") in PRESETS else ""
    preset = goal_preset(selection, material)
    config = PRESETS.get(preset, {})
    text = goal_text(preset, detail)
    return Intent(text, mode, revision, bool(finished), config.get("finish_condition") or finish_condition(text),
                  room.get("exam") or room.get("due") or "", selection, preset, detail, config.get("strategy", ""))


def _one(choices):
    return choices[0] if len(choices) == 1 else ""


def _focus_sources(graph, room, current_ref, choice):
    possible = []
    for node in graph.get("nodes", ()):
        options = node_candidates(node)
        if choice and choice not in options:
            continue
        if not choice and len(options) != 1:
            continue
        for source in node_sources(node, room.get("ids", ())):
            at_focus = (source["doc"], source["page"]) == (current_ref.get("doc"), current_ref.get("page"))
            possible.append((not at_focus, options[0], node, source))
            if at_focus:
                break
    return possible


_ALLOWED = """WITH allowed AS (
    SELECT json_extract(value,'$[0]') AS course, json_extract(value,'$[1]') AS doc
    FROM json_each(?)
)"""
# If an owner revokes a semantic link, do not read old marks through that link.
# Other legitimate sources in the same course are unaffected.
_VISIBLE = """FROM lm_observation o JOIN allowed a ON a.course=o.course AND a.doc=o.doc
    WHERE NOT EXISTS (
        SELECT 1 FROM lm_occurrence x JOIN lm_capability c ON x.concept=c.concept
        JOIN json_each(x.source,'$.refs') r
        WHERE x.course=o.course AND x.state='revoked' AND c.id=o.capability
          AND json_extract(r.value,'$.doc')=o.doc AND json_extract(r.value,'$.page')=o.page
    )"""
_FIELDS = "o.event,o.course,o.doc,o.page,o.happened,o.status,o.capability,o.rubric,o.helped,o.sequence"
_LOCAL = _ALLOWED + " SELECT " + _FIELDS + " " + _VISIBLE + """
    AND o.course=? AND (?='' OR o.capability=?) ORDER BY o.happened DESC,o.sequence DESC LIMIT 4"""
_RELATED = _ALLOWED + ", ranked AS (SELECT " + _FIELDS + """,
    row_number() OVER (PARTITION BY o.course,o.capability ORDER BY o.happened DESC,o.sequence DESC) AS position """ + _VISIBLE + """
    AND o.course<>? AND o.capability IN (SELECT value FROM json_each(?))
) SELECT event,course,doc,page,happened,status,capability,rubric,helped,sequence FROM ranked
  WHERE position=1 ORDER BY happened DESC,course,event"""


class LearningModel(Store):
    def __init__(self, db, *, cross_course=True, proactive=True):
        super().__init__(db)
        self.cross_course = _finish_mode("MENTOR_CROSS_COURSE", cross_course)
        self.proactive = _finish_mode("MENTOR_LEARNING_PROACTIVE", proactive)

    def _graph(self, course, room):
        row = self.db.execute("SELECT body FROM course_maps WHERE course=? AND revision=?",
                              (course, room.get("outline", {}).get("revision"))).fetchone()
        return json.loads(row[0]) if row else {}

    def intent(self, course, room, material, override=None):
        return _intent(self,course,room,material,override)

    def _target(self, course, room, docs, graph, ref, intent, focus, question, focus_node=None):
        selected = next((node for node in graph.get("nodes", ()) if node["id"]==focus_node),None) if focus_node else None
        if selected and active_source(room,docs,ref.get("doc"),ref.get("page")) and any(
                (source["doc"],source["page"])==(ref["doc"],ref["page"])
                for source in node_sources(selected,room.get("ids", ()))):
            graph = dict(graph,nodes=[selected])
            focus, question = selected["label"], ""
        else:
            selected = None
        support = _node_context(graph)
        active_revision = room.get("outline", {}).get("revision")
        explicit = next((match for field in (question, focus, "" if selected else intent.text)
                         if (match := _one(candidates(field, support)))), "")
        possible = [match for match in _focus_sources(graph, room, ref, explicit)
                    if active_source(room, docs, match[3]["doc"], match[3]["page"])]
        possible.sort(key=lambda x:x[0])
        for away, choice, node, source in possible:
            if away and not (explicit or len({p[1] for p in possible}) == 1):
                continue
            binding = self.db.execute("SELECT concept,state FROM lm_occurrence WHERE course=? AND node=? AND revision=?",
                                      (course, node["id"], active_revision)).fetchone()
            if not binding or (binding[1] == "approved" and binding[0] == CAPABILITIES[choice].concept.id):
                return CAPABILITIES[choice], source
        # Explicit cross-subject questions can use a known teaching relation when
        # the material is anchored. A revoked or ambiguous match stays local.
        if not selected and explicit and not possible and active_source(room, docs, ref.get("doc"), ref.get("page")):
            return CAPABILITIES[explicit], ref
        return self._local_target(course, room, docs, graph, ref, intent, focus, question)

    def _local_target(self, course, room, docs, graph, ref, intent, focus, question):
        """Select a single published node for an open-ended local learning goal."""
        phrases = [normalized(text) for text in (question, focus, intent.text) if text]
        matches = []
        anchored = []
        for node in graph.get("nodes", ()):
            title = (node.get("label") or "").strip()
            if not title or len(title) < 2:
                continue
            available = [source for source in node_sources(node, room.get("ids", ()))
                         if active_source(room, docs, source["doc"], source["page"])]
            if not available:
                continue
            current = next((source for source in available if (source["doc"], source["page"])
                            == (ref.get("doc"), ref.get("page"))), None)
            names = [normalized(v) for v in (title, *node.get("aliases", ())) if len(v.strip()) >= 2]
            named = any(contains(phrase, name) for phrase in phrases for name in names)
            if named:
                matches.append((node, current or available[0]))
            if current:
                anchored.append((node, current))
        scoped = matches if matches else anchored
        if len(scoped) != 1:
            return None, ref
        node, source = scoped[0]
        revision = room.get("outline", {}).get("revision")
        row = self.db.execute("SELECT concept FROM lm_occurrence WHERE course=? AND node=? AND revision=?",
                              (course, node["id"], revision)).fetchone()
        identity = row[0] if row and row[0].startswith("local:") else "local:" + fingerprint((course,node["id"]))[:18]
        label = node["label"][:160]
        objective = (node.get("goal") or "能用自己的话说明" + label)[:200]
        concept = Concept(identity,label,course,tuple(node.get("aliases", ())[:12]),"")
        return Capability("apply:" + identity,concept,label,(objective,)), source

    def _allowed(self, rooms, docs, course, outgoing, authorized):
        result = []
        for key, room in rooms.items():
            if key == "home" or (key != course and not self.cross_course):
                continue
            members = [doc for doc in room.get("ids", ()) if active_source(room, docs, doc)]
            if outgoing and key != course:
                members = ([doc for doc in members if authorized(key, doc)] if authorized
                           else self.authorization(key, members))
            result.extend([key, doc] for doc in members)
        return payload(result)

    def _claim_rows(self, course, room, docs, ref, latest_evidence, *, outgoing):
        visible, signatures, corrections = [], [], []
        rows = self.db.execute("""SELECT id,revision,text,basis,state,source FROM lm_claim
                                WHERE course=? AND state<>'forgotten' ORDER BY rowid DESC LIMIT 50""", (course,))
        for identity, revision, text, basis, state, raw in rows:
            source = json.loads(raw)
            doc, page = source.get("doc"), source.get("page")
            if doc and not active_source(room, docs, doc, page):
                continue
            focused = bool((doc, page) == (ref.get("doc"), ref.get("page")) or (not doc and not ref))
            if outgoing and not focused:
                continue
            stale = (doc and source.get("version") is not None
                     and docs[doc].get("version") != source["version"])
            fresh = any(
                row[5] == PASS and row[6] == source.get("capability") and row[2:4] == (doc, page)
                and row[0] != source.get("id")
                and (row[4], row[9]) > (source.get("at", ""), source.get("sequence", 999999999))
                for row in latest_evidence
            )
            if state == "active" and (stale or fresh):
                state = "outdated"
            claim = asdict(Claim(identity, revision, text, basis, state))
            signatures.append((identity, revision, state))
            if not outgoing:
                visible.append(claim | {"focused": focused})
            elif state == "active":
                visible.append({"text": text, "status": "待本人核对"})
            if state == "corrected" and focused and not stale:
                corrections.append({"text": text, "status": "本人更正"})
        return visible[:8] if outgoing else visible, signatures, corrections[:4]

    def context(self, course, room, docs, graph=None, *, rooms=None, focus="", question="", ref=None,
                outgoing=True, authorized=None, now=None, intent_override=None, focus_node=None):
        """Depend on the current goal, actual attempts, and directly relevant skills."""
        rooms = (rooms or {}) | {course: room}
        graph = graph or {}
        ref = ref or {}
        material = docs.get(ref.get("doc")) or next((docs[i] for i in room.get("ids", ()) if i in docs), {})
        intent = self.intent(course, room, material, intent_override)
        cap, source = self._target(course, room, docs, graph, ref, intent, focus, question, focus_node)
        cap_id = cap.id if cap else ""
        allowed = self._allowed(rooms, docs, course, outgoing, authorized)
        local = [row for row in self.db.execute(_LOCAL, (allowed, course, cap_id, cap_id))
                 if active_source(room, docs, row[2], row[3])]
        related_rows = []
        if cap and cap.id in CAPABILITIES and self.cross_course:
            dependencies = (cap.id, *cap.uses, *cap.requires)
            selected = {}
            conflicts = set()
            for row in self.db.execute(_RELATED, (allowed, course, payload(dependencies))):
                if active_source(rooms.get(row[1]), docs, row[2], row[3]):
                    prior = selected.setdefault(row[6], row)
                    if prior[4] == row[4] and prior[5] != row[5]:
                        conflicts.add(row[6])
            related_rows = [r for r in selected.values() if r[6] not in conflicts and r[5] == PASS
                            and not r[8] and recent_enough(r[4], now)][:4]
        evidence, related, refs = [], [], {}
        for rows, result in ((local, evidence), (related_rows, related)):
            for row in rows:
                event, origin, doc, page, happened, status, capability, _, _, sequence = row
                identity = "r" + str(len(refs)+1)
                detail = dict(kind="observation", id=event, course=origin, doc=doc, page=page, at=happened,
                              sequence=sequence, status=status, capability=capability, version=docs[doc].get("version"))
                refs[identity] = detail
                entry = dict(label=CAPABILITIES[capability].label, observed=CAPABILITIES[capability].label,
                             status=status, ref=identity)
                if not outgoing:
                    entry.update(sourceTitle=docs[doc].get("name", ""), course=origin, doc=doc, page=page, at=happened)
                result.append(entry)
        claims, signatures, corrections = self._claim_rows(course, room, docs, ref, local, outgoing=outgoing)
        local_pass = bool(cap and local and local[0][5] == PASS and not local[0][8])
        unknowns = list(cap.criteria) if cap and not local_pass else []
        if cap and cap.id not in CAPABILITIES:
            unknowns.append(intent.finish_condition)
        elif not cap and intent.text:
            unknowns = [intent.finish_condition]
        target = cap.label if cap else intent.text
        record = dict(intent=asdict(intent), capability=cap_id, target=target, local_evidence=evidence,
                      related_experience=related, unknowns=unknowns,
                      active_claims=claims if outgoing else [c for c in claims if c["state"] == "active"],
                      learner_corrections=corrections, refs=refs)
        record["dependency_stamp"] = dict(
            course=course, focus=focus, focus_node=focus_node, question=question, ref=ref,
            intent_override=intent_override, outgoing=outgoing,
            digest=fingerprint([room.get("outline", {}).get("revision"), intent.revision, record, signatures]))
        if not outgoing:
            record.update(related=related, claims=claims, source=source)
        return record

    def dependencies_valid(self, stamp, rooms, docs, *, now=None):
        course = stamp.get("course")
        room = rooms.get(course)
        if room is None or room.get("archive"):
            return False
        fresh = self.context(course, room, docs, self._graph(course, room), rooms=rooms, now=now,
                             focus_node=stamp.get("focus_node"),
                             **{name:stamp[name] for name in ("focus","question","ref","outgoing","intent_override")})
        return fresh["dependency_stamp"]["digest"] == stamp.get("digest")

    def gaps(self, course, room, docs, graph=None, *, rooms=None, now=None, outgoing=False):
        ref = room.get("learning", {}).get("position") or room.get("bookmark")
        result = self.context(course, room, docs, graph, rooms=rooms, now=now, outgoing=outgoing, ref=ref)
        source = result.get("source", {})
        doc = docs.get(source.get("doc"), {})
        first = next((t for t in doc.get("tasks", ()) if t.get("page") == source.get("page") and not t.get("done")), None)
        active = self.proactive and not result["intent"]["finished"]
        return dict(intent=result["intent"], capability=result["capability"], target=result["target"],
                    unknowns=result["unknowns"] if active else [],
                    evidenceKind=bool(result["related_experience"]),
                    suggested=(dict(doc=doc["id"], page=first["page"], uid=first["uid"])
                               if active and first and result["unknowns"] else None))
