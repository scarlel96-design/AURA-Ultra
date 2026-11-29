import unittest
from verify_publisher import PRIMARY, valid_status, redirect_ok

class PublisherTests(unittest.TestCase):
    def test_exact_primary_and_subkey(self):
        sub = "A"*40
        good = f"[GNUPG:] VALIDSIG {sub} 2026-11-30 1796000000 0 4 0 1 10 00 {PRIMARY}"
        self.assertTrue(valid_status(good,{PRIMARY,sub}))
        for invalid in (good.replace(PRIMARY,"B"*40),good.replace(sub,"B"*40),good.replace(" 10 00 "," 2 00 "),good+"\n[GNUPG:] REVKEYSIG x",good+"\n"+good,""):
            self.assertFalse(valid_status(invalid,{PRIMARY,sub}))
    def test_no_maven_redirect(self):
        url="https://repo.maven.apache.org/maven2/a.jar"
        self.assertFalse(redirect_ok(url,url,"https://github.com/a.jar",False))
        self.assertFalse(redirect_ok(url,url,"https://repo1.maven.org/maven2/a.jar",False))
    def test_release_only_single_redirect(self):
        url="https://github.com/JetBrains/kotlin/releases/download/v2.4.21/kotlin-compiler-embeddable-2.4.21.jar"
        target="https://release-assets.githubusercontent.com/path"
        self.assertTrue(redirect_ok(url,url,target,True))
        for bad in ("http://release-assets.githubusercontent.com/path","https://release-assets.githubusercontent.com.evil.test/path","https://user@release-assets.githubusercontent.com/path","https://release-assets.githubusercontent.com:444/path"):
            self.assertFalse(redirect_ok(url,url,bad,True))
        self.assertFalse(redirect_ok(url,target,target,True))

if __name__=="__main__":
    unittest.main()
