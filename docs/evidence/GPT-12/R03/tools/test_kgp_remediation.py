"""Reject incorrect scratch configuration and forbidden WFF entries."""
import unittest
from run_candidate import candidate_root, candidate_wff, require_kgp, verify_resource_only

class RemediationTests(unittest.TestCase):
    def test_root_exact(self):
        text = 'plugins {\n    id("com.android.application") version "9.1.1" apply false\n}\n'
        result = candidate_root(text)
        self.assertIn('classpath("org.jetbrains.kotlin:kotlin-gradle-plugin:2.4.21")', result)
        self.assertIn('version "9.5.3"', result)
        for value in (text + text, text.replace("9.1.1", "9.5.3"), result):
            with self.assertRaises(ValueError):
                candidate_root(value)

    def test_wff_selective(self):
        self.assertEqual(candidate_wff("android {\n}\n"), "android {\n    enableKotlin = false\n}\n")
        for value in ("", "android {\n    enableKotlin = true\n}\n", "android {\n}\nandroid {\n}\n"):
            with self.assertRaises(ValueError):
                candidate_wff(value)

    def test_resolved_kgp(self):
        fixed = "org.jetbrains.kotlin:kotlin-gradle-plugin:2.4.21"
        old = "org.jetbrains.kotlin:kotlin-gradle-plugin:2.2.10"
        require_kgp({fixed})
        for modules in (set(), {old}, {fixed,old}):
            with self.assertRaises(ValueError):
                require_kgp(modules)

    def test_apk_entries(self):
        verify_resource_only(["AndroidManifest.xml","resources.arsc","res/raw/watchface.xml"])
        for bad in ("classes.dex","CLASSES2.DEX","kotlin/kotlin.kotlin_builtins","x.kotlin_module","lib/arm64-v8a/libx.so","x.class","AndroidManifest.xml"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                verify_resource_only(["AndroidManifest.xml",bad])

if __name__ == "__main__":
    unittest.main()
