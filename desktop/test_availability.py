"""Unseen assessment inputs deliberately stay outside this development suite."""
import json
import unittest
from datetime import datetime, timedelta

from availability import parse

NOW = datetime(2027, 1, 4, 8)


class TestAvailability(unittest.TestCase):
    def plan(self, message, minutes, previous=None, slots=None):
        actual = parse(message, NOW, previous)
        self.assertEqual(actual["kind"], "plan", message)
        self.assertEqual(actual["day"], NOW.date().isoformat())
        self.assertEqual(actual["minutes"], minutes, message)
        self.assertEqual(actual["slots"], slots or [], message)
        return actual

    def test_duration_forms(self):
        for phrase, total in (
            ("半小时", 30), ("俩钟头", 120), ("一小时半", 90), ("一个半钟头", 90),
            ("两个半小时", 150), ("一小时零五分钟", 65), ("一刻钟", 15),
            ("三刻钟", 45), ("1.5小时", 90), ("一小时三十五分钟", 95),
            ("1h15min", 75), ("四十分钟", 40), ("１．２５ 小时", 75),
            ("三分之二小时", 40), ("3/4小时", 45), ("75mins", 75),
        ):
            with self.subTest(phrase=phrase):
                self.plan(f"今晚我只能腾出{phrase}复习", total)

    def test_multiple_periods(self):
        self.plan("今天午休能读四十分钟，晚上还有一个半小时可以学", 130)
        self.plan("今天我有空的时间是10:15-10:45和18:40到19:30", 80,
                  slots=[["10:15", 30], ["18:40", 50]])
        self.plan("中午十二点半到一点半，晚上七点一刻到八点能复习", 105,
                  slots=[["12:30", 60], ["19:15", 45]])
        self.plan("今晚19点开始可以学一小时十五分", 75, slots=[["19:00", 75]])
        self.plan("今天从现在学到9:20", 80, slots=[["08:00", 80]])
        self.plan("今晚20:00到21:30，一共90分钟，帮我排下", 90,
                  slots=[["20:00", 90]])

    def test_mixed_mentions(self):
        self.plan("今天复习了60分钟，晚上还剩40分钟", 40)
        self.plan("昨天我学了两小时，今天只有半小时能学", 30)
        self.plan("明天考试，我今天可以腾出50分钟自习", 50)
        self.plan("今天我能自习35分钟，明天有俩小时", 35)
        self.plan("能不能帮我排一下今天的复习计划，只有30分钟", 30)
        case = self.plan("今晚只有半小时，帮我排课。另外上面这题还是不懂", 30)
        self.assertTrue(case["handoff"])

    def test_no_hijack(self):
        for q in (
            "今天这道题我做了30分钟，还是不懂", "老师，今晚用十分钟讲一下函数极值",
            "今天的考试时间是90分钟吗", "我今天看了2小时视频，帮忙总结内容",
            "我室友今晚只有一小时，帮他想想", "今晚有30分钟，但别改课表",
            "明天上午九点到十点能复习", "今天已经学了两个半小时了",
            "老师，请问你今天有半小时答疑吗", "今天我有一小时的会议",
            "我没说今天只有45分钟", "我今天有40分钟，但课表不改",
            "今天用30分钟能搞懂这个吗？还是说我得多学一点？",
            "我今晚只剩三十分钟用来休息", "今天帮我计时十分钟",
            "如果今天只有30分钟能复习，应该怎么做呢", "我今天花45分钟能看完吗",
            "班主任，别帮我排课，我有50分钟想自己安排", "昨天用了一刻钟",
        ):
            with self.subTest(q=q):
                self.assertNotEqual(parse(q, NOW)["kind"], "plan")
        self.assertEqual(parse("今天别催我", NOW)["kind"], "quiet")

    def test_unclear_inputs(self):
        for q in (
            "今天大概有30到50分钟可以学", "今天或许能学半小时或者一小时",
            "今晚19:00-20:30和20:00-21:00可以学习", "今天我能学28小时",
            "今晚可以学到几点？帮我排课", "今天我可以学1/0小时",
            "今晚有19:20-19:50和20分钟可以学", "我今天能学23:50到24:30",
        ):
            with self.subTest(q=q):
                state = parse(q, NOW)
                self.assertEqual(state["kind"], "clarify")
                self.assertIsNone(state["minutes"])
                self.assertTrue(state["prompt"])

    def test_followup(self):
        unclear = parse("今天能学半小时还是一小时还不确定", NOW)
        self.assertEqual(unclear["kind"], "clarify")
        first = self.plan("四十分钟", 40, unclear)
        replacement = self.plan("不是四十分钟，是二十五分钟", 25, first)
        self.plan("再加15分钟", 40, replacement)
        self.assertEqual(first["minutes"], 40)
        self.assertEqual(parse("不是今天，是明天", NOW, first)["kind"], "none")
        self.assertNotEqual(parse("改成20分钟", NOW+timedelta(days=1), first)["kind"], "plan")
        self.assertNotIn("四十", json.dumps(first, ensure_ascii=False))

    def test_available_time_and_requested_arrangement(self):
        self.assertFalse(self.plan("我今天只有20分钟", 20)["requested"])
        asked = parse("帮我调整今天的学习日程", NOW)
        self.assertEqual(asked["kind"], "clarify")
        self.assertTrue(asked["requested"])
        self.assertTrue(self.plan("今天只有20分钟", 20, asked)["requested"])

    def test_slot_edits(self):
        slots = [["14:00", 45], ["19:00", 60]]
        proposal = self.plan("今天14:00-14:45和19:00-20:00可用", 105, slots=slots)
        smaller = self.plan("第一段改成30分钟", 90, proposal, [["14:00", 30], ["19:00", 60]])
        later = self.plan("第二段推迟半小时", 90, smaller, [["14:00", 30], ["19:30", 60]])
        single = self.plan("取消第一段", 60, later, [["19:30", 60]])
        self.plan("时长改成45分钟", 45, single, [["19:30", 45]])
        self.assertEqual(parse("缩短10分钟", NOW, later)["kind"], "clarify")
        self.assertEqual(proposal["slots"], slots)

    def test_budget_scope_and_day(self):
        self.plan("我下午1点到2点能练习，这一小时帮忙排一下",60,slots=[["13:00",60]])
        for phrase in ["我跟弟弟一起想排今天的课，先排50分钟", "今天还是明天我还没想好，帮我排半小时", "今天学习要分段，按每段15分钟安排吧"]:
            with self.subTest(phrase=phrase):
                asked=parse(phrase,NOW)
                self.assertEqual(asked["kind"],"clarify")
                self.assertEqual(parse("今天我总共能学55分钟，前10分钟也包括在内",NOW,asked)["minutes"],55)
        for q in ["这句话怎么翻译？我今天只有15分钟", "今天坐两个小时火车，路上怎么学习"]:
            self.assertNotEqual(parse(q,NOW)["kind"],"plan")

    def test_purpose_and_ownership_before_duration(self):
        self.plan("今天有30分钟，就按30分钟给我排",30)
        for message in ("您今晚五点到七点有空吗，我想问一下作业", "午休有半小时能睡一会儿", "今天从九点到十点我要去打球"):
            self.assertEqual(parse(message,NOW)["kind"],"none")
        ask=parse("请给我做个今天的复习计划",NOW)
        self.assertEqual(ask["kind"],"clarify")
        answer=self.plan("今晚8点到9点这段能用",60,ask,slots=[["20:00",60]])
        self.assertFalse(answer["handoff"])

    def test_explicit_free_time_for_windows(self):
        self.plan("今天刚背了十五分钟单词，现在还能用四十分钟看书",40)
        self.plan("今天下午三点到五点可以学习",120,slots=[["15:00",120]])
        for message in ("今天下午三点到五点去社团","今天本来想学20分钟但没学成","今晚八点到九点是社团演出"):
            self.assertEqual(parse(message,NOW)["kind"],"none")
