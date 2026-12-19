"""Local heading extraction and conservative, source-bound mention links."""
import unittest
from course_graph import build_graph


def indexed(*documents):
    graph = build_graph(({"id": str(i)}, pages) for i, pages in enumerate(documents))
    return graph, {node["label"]: node for node in graph["nodes"]}


class LocalTopics(unittest.TestCase):
    def test_no_prose_fallback_formula_ocr_or_steps(self):
        pages = [
            ["目录", "1.2.3", "27 / 35", "24", "一、", "........... 27"],
            ["第0步：初始化", "第 1 步", "– 若目标值下降则返回", "步骤二：终止"],
            ["xxxxxxx ffffffffffff", "𝑥𝑥 ≤ 𝑦𝑦", "𝑧𝑧∈S", "cc � xx", "min cx", "x1 + x2 = 1"],
            ["在其他条件均不变的情况下，数据量会随着时间", "的变化而不断增大",
             "因此不允许从任意一个片段中选择", "一个新的标题。"],
        ]
        graph, items = indexed(pages)
        self.assertFalse(items)
        self.assertTrue(graph["warnings"])

    def test_precise_sources_for_glossary_and_explicit_preconditions(self):
        pages = [[], ["目录", "第1章 收敛速度", "– 残差 (Residual)：真实值与预测值之差。",
                      "先修知识：极限", "若目标函数满足某些条件", "可以采用下面的算法"],
                 ["极限", "Step 1: initialize", "第2步：更新"]]
        graph, items = indexed(pages)
        self.assertEqual(set(items), {"收敛速度", "残差", "极限"})
        self.assertIn("Residual", items["残差"]["aliases"])
        self.assertEqual(len(graph["edges"]), 1)
        self.assertEqual(graph["edges"][0]["reason"], pages[1][3])
        ref = items["残差"]["refs"][0]
        self.assertEqual((ref["page"], ref["line"], ref["quote"]), (2, 2, pages[1][2]))

    def test_repeated_mentions_require_whole_term_and_distinct_pages(self):
        a = [["可行解：满足全部约束的解。"]]
        b = [["方法一", "计算一个可行解，观察结果。", "另一个可行解。"],
             ["方法二", "如果找到了更好的可行解，就继续。"]]
        c = [["不可行解"], ["非可行解"], ["可行解集合"], ["最优可行解"], ["可行解集"]]
        _, items = indexed(a, b, c, b[:1])
        refs = items["可行解"]["refs"]
        self.assertEqual([(r["doc"], r["page"], r["line"]) for r in refs],
                         [("0", 1, 0), ("1", 1, 1), ("1", 2, 1)])
        self.assertEqual(refs[1]["quote"], b[0][1])
        self.assertIn("不可行解", items)
        self.assertIn("可行解集合", items)

    def test_preserve_wrapped_heading_quotes_without_changing_line_numbers(self):
        page = ["结构化建模方法与", "决策流程", "在实际问题中，建模有多个不同阶段。"]
        _, items = indexed([page])
        self.assertEqual(set(items), {"结构化建模方法与决策流程"})
        first = items["结构化建模方法与决策流程"]["refs"][0]
        self.assertEqual(first["quote"], page[first["line"]])
        self.assertEqual(first["context"], page[first["contextLine"]])
        self.assertEqual(first["contextLine"], 1)

    def test_dense_prose_does_not_crowd_out_other_chapters(self):
        pages = [[f"第{i}章 运筹模型 {i}", *["计算过程中需要给定一个初始",
                  "的解，随后迭代求出新的数值", "直到满足条件", "步骤三：终止"] * 20]
                 for i in range(1, 51)]
        graph, items = indexed(pages, [["线性回归"]])
        self.assertEqual(len(items), 51)
        self.assertIn("线性回归", items)
        self.assertFalse(any("上限" in x for x in graph["warnings"]))


if __name__ == "__main__":
    unittest.main()
