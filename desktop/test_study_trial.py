"""Synthetic records only. No contact with participants or the daily Mentor profile."""
from copy import deepcopy
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from study_trial import HOUR, analyze, blinded, number, read_grades, read_records, validate


T0 = 1_767_262_800_000
END = T0 + 72 * HOUR


def sample(n=1, complete=True):
    data = dict(id=f"{n:016x}", version=1, mode="learning", start=T0-9000, arm=n, anchor=T0,
                schema="md-pilot-1", rounds=[])
    for i, key in enumerate("AB" if n <= 2 else "BA"):
        r = dict(key=key, method="guided" if i == n % 2 else "direct", entered=T0-8000+i*1000,
                 done=T0-7500+i*1000, blind=f"{100*n+i:016x}")
        if complete:
            x=T0+24*HOUR+i*2000
            r.update(open=x, end=END, answer="5/16" if key=="A" else "24%", answered=x+1,
                     sent=x+2, reason="只看条件内的交易或报告", alone=True)
            data["version"]=5
        data["rounds"].append(r)
    return data


class TrialTest(unittest.TestCase):
    def test_crossover_and_denominator(self):
        records = [validate(sample(n, complete=n<4)) for n in (1,2,3,4)]
        records[0]["rounds"][0]["alone"]=False
        records[1]["rounds"][0]["answer"]="0.4"
        marks={x["token"]:1 for x in blinded(records,END)}
        marks["T"+records[2]["rounds"][0]["blind"]]=0
        summary,pairs,reminders=analyze(records,marks,END)
        self.assertEqual(len(pairs),4)
        self.assertEqual(reminders,[])
        self.assertEqual(summary["participants"]["returned_any"],3)
        self.assertEqual(summary["education"]["guided"]["denominator"],4)
        self.assertEqual(summary["education"]["guided"]["incorrect"],1)
        self.assertEqual(summary["education"]["guided"]["pass"],2)
        self.assertEqual(summary["education"]["direct"]["reason_incorrect"],1)
        self.assertEqual(summary["education"]["direct"]["assisted"],1)
        self.assertEqual(summary["education"]["direct"]["no_return_record"],1)
        self.assertEqual(summary["education"]["direct"]["independent_pass_rate"],.25)

    def test_observation_window_and_interruption(self):
        row=sample(2,False)
        r=row["rounds"][0]
        r.update(open=END,end=END)
        validate(row)
        summary,_,_=analyze([row],{},END-1)
        self.assertEqual(summary["participants"]["pending"],1)
        self.assertIsNone(summary["education"]["guided"]["independent_pass_rate"])
        summary,_,_=analyze([row],{},END)
        self.assertEqual(summary["education"]["guided"]["unfinished"],1)
        for t in [END+1,T0+24*HOUR-1]:
            r["open"]=t
            with self.assertRaises(ValueError):
                validate(row)

    def test_invalid_records(self):
        for key,value in [("answer","0/0"),("reason",""),("method","bad"),("alone","true"),("answered",T0)]:
            row=sample()
            row["rounds"][0][key]=value
            with self.assertRaises(ValueError):
                validate(row)
        self.assertEqual(number("31.25%"),number("5/16"))
        self.assertEqual(number(".24"),number("6/25"))

    def test_blind_export(self):
        row=sample()
        row["rounds"][0]["reason"]="=1+2"
        sheet=blinded([row],END)
        self.assertEqual(set(sheet[0]),{"token","item","reason","rubric","grade"})
        self.assertTrue(sheet[0]["reason"].startswith("理由"))
        self.assertNotIn(row["id"],str(sheet))
        self.assertFalse(blinded([row],END-1))
        with TemporaryDirectory() as work:
            file=Path(work)/"grades.csv"
            with file.open("w",encoding="utf8",newline="") as f:
                out=csv.DictWriter(f,fieldnames=list(sheet[0]))
                out.writeheader();out.writerows(sheet)
            with self.assertRaises(ValueError):
                read_grades(file,sheet)

    def test_deduplication_and_withdrawal(self):
        with TemporaryDirectory() as work:
            folder=Path(work)
            for i,record in enumerate([sample(1,False),sample(),sample(),sample(2)]):
                (folder/f"{i}.json").write_text(json.dumps(record),encoding="utf8")
            self.assertEqual(len(read_records(folder)),2)
            self.assertEqual(read_records(folder,[sample()["id"]]),[sample(2)])
            amended=deepcopy(record)
            amended["version"]+=1
            amended["rounds"][0]["answer"]="1/3"
            (folder/"extra.json").write_text(json.dumps(amended),encoding="utf8")
            with self.assertRaises(ValueError):
                read_records(folder)

    def test_notification_request_does_not_infer_click_or_delivery(self):
        record=dict(id="a"*16,version=2,mode="reminder",schema="md-pilot-1",start=T0,arm=1,
                    rounds=[dict(method="todo",item=0,due=T0+HOUR,end=T0+HOUR*3//2),
                            dict(method="booked",item=1,due=T0+2*HOUR,end=T0+HOUR*5//2,requested=T0+2*HOUR+1)])
        summary,_,_=analyze([validate(record)],{},END)
        self.assertEqual(summary["reminder"]["booked"]["requested"],1)
        self.assertEqual(summary["reminder"]["booked"]["clicked"],0)
        self.assertEqual(summary["reminder"]["booked"]["shown"],0)
        self.assertEqual(summary["reminder"]["booked"]["sent"],0)
        self.assertEqual(summary["self_reported_notifications"]["unknown"],1)
        self.assertEqual(summary["education"]["guided"]["denominator"],0)


if __name__=="__main__":
    unittest.main()
