"""Transactional profile-local storage. The application owns the connection."""
from dataclasses import astuple, asdict
import hashlib
import json
from uuid import uuid4

from .contracts import Claim, Occurrence
from .mapping import CAPABILITIES, node_candidates, node_sources, normalized
from .policy import checked_observation, INTENT_MODES, PRESETS


def payload(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def fingerprint(obj):
    return hashlib.sha256(payload(obj).encode("utf-8")).hexdigest()


_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS lm_meta (name TEXT PRIMARY KEY, value TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS lm_concept
       (id TEXT PRIMARY KEY, domain TEXT NOT NULL, label TEXT NOT NULL, body TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS lm_capability
       (id TEXT PRIMARY KEY, concept TEXT NOT NULL, rubric TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS lm_occurrence
       (course TEXT NOT NULL, revision TEXT NOT NULL, node TEXT NOT NULL, concept TEXT NOT NULL,
        source TEXT NOT NULL, state TEXT NOT NULL, PRIMARY KEY(course, node))""",
    """CREATE TABLE IF NOT EXISTS lm_outline
       (course TEXT PRIMARY KEY, revision TEXT NOT NULL)""",
    """CREATE INDEX IF NOT EXISTS lm_occurrence_state ON lm_occurrence(course,state,concept)""",
    """CREATE TABLE IF NOT EXISTS lm_binding_decision
       (course TEXT NOT NULL, node TEXT NOT NULL, basis TEXT NOT NULL,
        concept TEXT NOT NULL, state TEXT NOT NULL, PRIMARY KEY(course, node))""",
    """CREATE TABLE IF NOT EXISTS lm_observation
       (course TEXT NOT NULL, event TEXT NOT NULL, question TEXT NOT NULL, capability TEXT NOT NULL,
        rubric TEXT NOT NULL, doc TEXT NOT NULL, page INTEGER NOT NULL, sequence INTEGER NOT NULL,
        happened TEXT NOT NULL, status TEXT NOT NULL, helped INTEGER NOT NULL,
        PRIMARY KEY(course,event,capability,rubric))""",
    """CREATE INDEX IF NOT EXISTS lm_by_capability
       ON lm_observation(capability,course,happened DESC,sequence DESC)""",
    """CREATE TABLE IF NOT EXISTS lm_cursor
       (course TEXT PRIMARY KEY, size INTEGER NOT NULL, last TEXT NOT NULL, docs TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS lm_authorization
       (course TEXT NOT NULL, doc TEXT NOT NULL, PRIMARY KEY(course,doc))""",
    """CREATE TABLE IF NOT EXISTS lm_intent
       (course TEXT PRIMARY KEY, saved TEXT NOT NULL, session TEXT NOT NULL,
        revision INTEGER NOT NULL, finished INTEGER NOT NULL, use_default INTEGER NOT NULL,
        saved_preset TEXT NOT NULL DEFAULT '', session_preset TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS lm_claim
       (id TEXT PRIMARY KEY, course TEXT NOT NULL, anchor TEXT NOT NULL, revision INTEGER NOT NULL,
        text TEXT NOT NULL, basis TEXT NOT NULL, state TEXT NOT NULL, source TEXT NOT NULL)""",
    """CREATE INDEX IF NOT EXISTS lm_claim_course ON lm_claim(course,anchor,state)""",
)


class Store:
    def __init__(self, db):
        self.db = db

    def migrate(self):
        rebuilding = not self.db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='lm_observation'").fetchone()
        recovering_outline = not self.db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='lm_occurrence'").fetchone()
        for statement in _SCHEMA:
            self.db.execute(statement)
        intent_columns = {row[1] for row in self.db.execute("PRAGMA table_info(lm_intent)")}
        for field in ("saved_preset", "session_preset"):
            if field not in intent_columns:
                self.db.execute(f"ALTER TABLE lm_intent ADD COLUMN {field} TEXT NOT NULL DEFAULT ''")
        if rebuilding:
            self.db.execute("DELETE FROM lm_cursor")
        if recovering_outline:
            self.db.execute("DELETE FROM lm_outline")
        self.db.execute("INSERT OR IGNORE INTO lm_meta VALUES('schema','1')")
        for cap in CAPABILITIES.values():
            c = cap.concept
            self.db.execute("INSERT OR IGNORE INTO lm_concept VALUES(?,?,?,?)",
                            (c.id, c.domain, c.label, payload(asdict(c))))
            self.db.execute("INSERT OR IGNORE INTO lm_capability VALUES(?,?,?)", (cap.id, c.id, cap.rubric))

    @staticmethod
    def _semantic_identity(node):
        definition = normalized(node.get("summary") or "")
        name = normalized(node.get("label") or "")
        if len(definition) < 12 or definition == name:
            return ""
        return fingerprint((name, definition))

    def _write_occurrence(self, course, revision, node, source, prior, decision, identity, known_identity):
        terms = node_candidates(node)
        label = (node.get("label") or "")[:160]
        signature = fingerprint(source)
        rules = prior.get(node["id"]) or ()
        if decision and decision[0] == signature:
            concept, state = decision[1:]
        elif len(terms) == 1:
            concept, state = CAPABILITIES[terms[0]].concept.id, "approved"
        else:
            # A uniquely matched, identical definition within this course may
            # move between pages. Identical titles alone never merge nodes.
            previous_local = rules[0] if rules and rules[0].startswith("local:") else None
            concept = previous_local or known_identity or "local:" + uuid4().hex
            state = "candidate" if terms else "local"
            self.db.execute("INSERT OR IGNORE INTO lm_concept VALUES(?,?,?,?)",
                            (concept, course, label, payload({"aliases": node.get("aliases", [])[:12]})))
        occurrence = Occurrence(course, revision, node["id"], concept, {"refs": source, "identity": identity}, state)
        course, revision, node_id, concept, source, state = astuple(occurrence)
        self.db.execute("INSERT INTO lm_occurrence VALUES(?,?,?,?,?,?)",
                        (course, revision, node_id, concept, payload(source), state))

    def publish(self, course, revision, graph, ids):
        """Index a published snapshot without copying quotations or answers."""
        prior = {}
        identities = {}
        for node, concept, state, raw in self.db.execute(
                "SELECT node,concept,state,source FROM lm_occurrence WHERE course=?", (course,)):
            prior[node] = (concept,state)
            identity = json.loads(raw).get("identity")
            if identity and concept.startswith("local:"):
                identities.setdefault(identity, []).append((node, concept))
        decisions = {node: (basis, concept, state) for node, basis, concept, state in self.db.execute(
            "SELECT node,basis,concept,state FROM lm_binding_decision WHERE course=?", (course,))}
        self.db.execute("DELETE FROM lm_occurrence WHERE course=?", (course,))
        membership = set(ids)
        nodes = graph.get("nodes", ())
        by_identity = {}
        for node in nodes:
            identity = self._semantic_identity(node)
            by_identity.setdefault(identity, []).append(node["id"])
        new_ids = {node["id"] for node in nodes}
        for node in nodes:
            sources = node_sources(node, membership)
            if sources:
                identity = self._semantic_identity(node)
                previous = identities.get(identity, ())
                known = previous[0][1] if (len(previous) == 1 and len(by_identity[identity]) == 1
                                            and previous[0][0] not in new_ids) else None
                self._write_occurrence(course, revision, node, sources, prior, decisions.get(node["id"]), identity, known)
        self.db.execute("INSERT OR REPLACE INTO lm_outline VALUES(?,?)", (course,revision))

    def _recover_outline(self, course, room, doc_ids):
        revision = room.get("outline", {}).get("revision")
        indexed = self.db.execute("SELECT revision FROM lm_outline WHERE course=?", (course,)).fetchone()
        if not revision:
            if indexed:
                self.db.execute("DELETE FROM lm_occurrence WHERE course=?", (course,))
                self.db.execute("DELETE FROM lm_outline WHERE course=?", (course,))
            return
        if indexed and indexed[0] == revision:
            return
        saved = self.db.execute("SELECT body FROM course_maps WHERE course=? AND revision=?", (course,revision)).fetchone()
        if saved:
            try:
                graph = json.loads(saved[0])
            except (TypeError, ValueError):
                return
            if isinstance(graph, dict) and isinstance(graph.get("nodes"), list):
                self.publish(course, revision, graph, doc_ids)

    def set_binding(self, course, node, revision, concept=None):
        """A local editor can approve a mapping or mark it revoked for this source."""
        row = self.db.execute("SELECT concept,source FROM lm_occurrence WHERE course=? AND node=? AND revision=?",
                              (course, node, revision)).fetchone()
        if not row or (concept and concept not in CAPABILITIES):
            raise ValueError("知识点映射已变化，请刷新后再操作。")
        current, body = row
        state = "approved" if concept else "revoked"
        value = CAPABILITIES[concept].concept.id if concept else current
        self.db.execute("INSERT OR REPLACE INTO lm_binding_decision VALUES(?,?,?,?,?)",
                        (course, node, fingerprint(json.loads(body)["refs"]), value, state))
        self.db.execute("UPDATE lm_occurrence SET concept=?,state=? WHERE course=? AND node=?",
                        (value, state, course, node))

    def sync_course(self, course, room, docs):
        """Project committed attempts once. The existing course ledger remains authoritative."""
        if course == "home":
            return
        proofs = room.get("proof", ())
        last = proofs[-1].get("id", "") if proofs else ""
        active_docs = sorted(i for i in room.get("ids", ()) if i in docs)
        self._recover_outline(course, room, active_docs)
        old = self.db.execute("SELECT size,last,docs FROM lm_cursor WHERE course=?", (course,)).fetchone()
        saved = json.loads(old[2]) if old else []
        if old and old[:2] == (len(proofs), last) and saved == active_docs:
            return
        removed = set(saved) - set(active_docs)
        for doc in removed:
            self.db.execute("DELETE FROM lm_authorization WHERE course=? AND doc=?", (course, doc))
            self.db.execute("DELETE FROM lm_observation WHERE course=? AND doc=?", (course, doc))
            self.db.execute("""UPDATE lm_claim SET source='{}',text='',basis='',state='forgotten', revision=revision+1
                               WHERE course=? AND json_extract(source,'$.doc')=?""", (course, doc))
        append_only = (old and 0 < old[0] <= len(proofs) and
                       old[1] == proofs[old[0] - 1].get("id", ""))
        start = old[0] if append_only else 0
        if not append_only:
            self.db.execute("DELETE FROM lm_observation WHERE course=?", (course,))
        additions = proofs[start:]
        if additions:
            wanted = {proof.get("id") for proof in additions}
            learning = room.get("learning", {})
            events = {}
            # Normal writes resolve the last answer in the latest few events.
            for _, event in reversed(learning.get("events", ())):
                identity = event.get("id")
                if identity in wanted:
                    events[identity] = event
                    wanted.remove(identity)
                    if not wanted:
                        break
            members = set(active_docs)
            for sequence, proof in enumerate(additions, start):
                if proof.get("doc") not in members:
                    continue
                observation = checked_observation(course, proof, learning.get("bank", {}), events, sequence)
                if observation:
                    self.db.execute("INSERT OR IGNORE INTO lm_observation VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                                    astuple(observation))
        self.db.execute("INSERT OR REPLACE INTO lm_cursor VALUES(?,?,?,?)",
                        (course, len(proofs), last, payload(active_docs)))

    def authorize(self, course, doc_ids):
        self.db.executemany("INSERT OR IGNORE INTO lm_authorization VALUES(?,?)",
                            ((course, doc) for doc in doc_ids))

    def revoke_authorization(self, course, doc_ids):
        self.db.executemany("DELETE FROM lm_authorization WHERE course=? AND doc=?",
                            ((course, doc) for doc in doc_ids))

    def authorization(self, course, doc_ids):
        allowed = set(doc_ids)
        return sorted(doc for (doc,) in self.db.execute(
            "SELECT doc FROM lm_authorization WHERE course=?", (course,)) if doc in allowed)

    def intent_record(self, course):
        return self.db.execute(
            """SELECT saved,session,revision,finished,use_default,saved_preset,session_preset
               FROM lm_intent WHERE course=?""", (course,)).fetchone() or ("", "", 0, 0, 0, "", "")

    def set_intent(self, course, text="", mode="session", revision=None, *, preset=""):
        saved, session, current, finished, use_default, saved_preset, session_preset = self.intent_record(course)
        if not isinstance(mode, str) or mode not in INTENT_MODES or not isinstance(text, str) or len(text) > 500:
            raise ValueError("请检查学习目标。")
        if not isinstance(preset,str) or (preset and preset!="auto" and preset not in PRESETS):
            raise ValueError("请选择有效的学习目标。")
        if revision is not None and (type(revision) is not int or revision != current):
            raise ValueError("学习目标已更新，请刷新后再修改。")
        if mode in ("course", "session") and not (text.strip() or preset):
            raise ValueError("请选择预设，或写下自己的学习目标。")
        if mode == "course":
            saved, session, finished, use_default = text.strip(), "", 0, 0
            saved_preset, session_preset = preset, ""
        elif mode == "session":
            session, finished, use_default = text.strip(), 0, 0
            session_preset = preset
        elif mode in ("default", "restore"):
            session, finished, use_default = "", 0, int(mode == "default")
            session_preset = ""
        else:
            finished = int(mode == "finish")
        self.db.execute(
            """INSERT OR REPLACE INTO lm_intent
               (course,saved,session,revision,finished,use_default,saved_preset,session_preset)
               VALUES(?,?,?,?,?,?,?,?)""",
            (course, saved, session, current+1, finished, use_default, saved_preset, session_preset))
        return current + 1

    def propose_claim(self, course, text, ref, context):
        source = context.get("refs", {}).get(ref) if isinstance(ref, str) else None
        if (not isinstance(source, dict) or source.get("course", course) != course
                or source.get("kind") not in {"statement", "observation"} or not source.get("id")):
            raise ValueError("找不到这条判断对应的本轮依据。")
        if not isinstance(text, str) or not text.strip() or len(text) > 280:
            raise ValueError("请简述可供本人核对的判断。")
        quote = source.get("quote") or source.get("statement") or ""
        identity = normalized("".join(quote.split())) if quote else source["id"]
        anchor = fingerprint((source["kind"], source.get("doc"), source.get("page"), identity))
        previous = self.db.execute("SELECT state FROM lm_claim WHERE course=? AND anchor=?",
                                   (course, anchor)).fetchone()
        if previous:
            return None
        marker = {key: source[key] for key in ("kind","id","doc","page","version","at","capability","sequence") if key in source}
        if "capability" not in marker and context.get("capability"):
            marker["capability"] = context["capability"]
        basis = quote[:220] or source.get("status") or "本轮作答"
        claim = Claim(uuid4().hex, 1, text.strip(), basis, "active")
        self.db.execute("INSERT INTO lm_claim VALUES(?,?,?,?,?,?,?,?)",
                        (claim.id, course, anchor, claim.revision, claim.text, claim.basis, claim.state, payload(marker)))
        return asdict(claim)

    def correct_claim(self, course, id, revision, text="", action="withdraw"):
        row = self.db.execute("SELECT text,basis,state,revision,source FROM lm_claim WHERE course=? AND id=?",
                              (course, id)).fetchone()
        if not row or type(revision) is not int or row[3] != revision or row[2] == "forgotten":
            raise ValueError("这条理解已更新，请刷新后再修改。")
        if action not in {"withdraw", "edit", "forget"} or not isinstance(text, str) or len(text) > 280:
            raise ValueError("请检查更正内容。")
        original, basis, _, current, raw_source = row
        source = json.loads(raw_source)
        if action == "edit" and not text.strip():
            raise ValueError("请填写要更正的内容。")
        updated = text.strip() if action == "edit" else (original if action == "withdraw" else "")
        state = {"withdraw": "withdrawn", "edit": "corrected", "forget": "forgotten"}[action]
        basis = basis if action != "forget" else ""
        self.db.execute("""UPDATE lm_claim SET text=?,basis=?,state=?,revision=revision+1,
                           source=CASE WHEN ?='forgotten' THEN '{}' ELSE source END WHERE course=? AND id=?""",
                        (updated, basis, state, state, course, id))
        return asdict(Claim(id,current+1,updated,basis,state)) | {
            key: source[key] for key in ("doc","page") if key in source
        }

    def clear(self, course):
        for table in ("lm_observation", "lm_cursor", "lm_intent", "lm_claim", "lm_binding_decision",
                      "lm_occurrence", "lm_outline", "lm_authorization"):
            self.db.execute("DELETE FROM " + table + " WHERE course=?", (course,))

    def rebuild_evidence(self):
        """Discard only the derived proof index. Host replay repopulates it."""
        self.db.execute("DELETE FROM lm_observation")
        self.db.execute("DELETE FROM lm_cursor")
