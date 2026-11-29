import unittest
from patch_constraints import ROOT_TARGETS,LINT_TARGETS,TARGETS,root_constraints,lint_constraints,require_exact_targets,require_clean_target_scan

class ConstraintTests(unittest.TestCase):
    def test_root(self):
        base='        classpath("org.jetbrains.kotlin:kotlin-gradle-plugin:2.4.21")\n'
        result=root_constraints(base)
        self.assertEqual(result.count('add("classpath"'),len(ROOT_TARGETS))
        for c in ROOT_TARGETS: self.assertIn(c,result)
        for bad in ("",base+base,result):
            with self.assertRaises(ValueError): root_constraints(bad)
    def test_lint_only(self):
        base="android {\n    enableKotlin = false\n}\n"
        result=lint_constraints(base)
        self.assertEqual(result.count('add("androidLintTool"'),len(LINT_TARGETS))
        self.assertNotIn('implementation(',result)
        self.assertIn("isCanBeDeclared",result)
        for bad in ("",base+base,result):
            with self.assertRaises(ValueError): lint_constraints(bad)
    def test_graph_negative(self):
        root=(":","buildscript","classpath")
        lint=(":apps:watchface","project","androidLintTool")
        runtime=(":apps:watchface","project","wff2DebugRuntimeClasspath")
        def graph(): return {root:{"modules":list(ROOT_TARGETS)},lint:{"modules":list(LINT_TARGETS)},runtime:{"modules":[]}}
        require_exact_targets(graph())
        for key in (root,lint):
            bad=graph();bad[key]["modules"].pop()
            with self.assertRaises(ValueError): require_exact_targets(bad)
            bad=graph();bad[key]["modules"].append(bad[key]["modules"][0].rsplit(":",1)[0]+":0.1")
            with self.assertRaises(ValueError): require_exact_targets(bad)
        bad=graph();bad[runtime]["modules"].append(ROOT_TARGETS[0])
        with self.assertRaises(ValueError): require_exact_targets(bad)
    def test_target_scan(self):
        clean={c:{"status":"NO_KNOWN_MATCH"} for c in TARGETS}
        require_clean_target_scan(clean)
        for state in ("MATCH","UNKNOWN"):
            bad=dict(clean);bad[TARGETS[0]]={"status":state}
            with self.assertRaises(ValueError): require_clean_target_scan(bad)
        bad=dict(clean);bad.pop(TARGETS[0])
        with self.assertRaises(ValueError): require_clean_target_scan(bad)

if __name__=="__main__": unittest.main()
