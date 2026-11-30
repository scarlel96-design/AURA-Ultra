import unittest
from unittest.mock import patch

from approved_poms import APPROVED, NS, approved_xml, digest, index, insert_exact
from isolated_callers import prove
from pathlib import Path
from tempfile import TemporaryDirectory


def component(group, name, version):
    return f'<component group="{group}" name="{name}" version="{version}"><artifact name="{name}-{version}.module"><sha256 value="{"1" * 64}"/></artifact></component>'


def xml(*members, verify="true", signature="false"):
    return (f'<verification-metadata xmlns="{NS}"><configuration><verify-metadata>{verify}</verify-metadata>'
            f'<verify-signatures>{signature}</verify-signatures></configuration><components>'
            + "\n".join(members) + '</components></verification-metadata>').encode()


class ApprovedTest(unittest.TestCase):
    def setUp(self):
        self.raw = xml(*(component(*c.split(":")) for c, _ in APPROVED))
        self.prior = index(self.raw)
        self.delta = {k: v[0] for k, v in APPROVED.items()}

    def test_additions_preserve_every_original_byte(self):
        actual = insert_exact(self.raw, self.prior, self.delta)
        self.assertEqual(index(actual), self.prior | self.delta)
        recovered = actual
        for (_, filename), sha in self.delta.items():
            start = recovered.index(f'<artifact name="{filename}">'.encode())
            end = recovered.index(b"</artifact>", start) + len(b"</artifact>")
            self.assertIn(sha.encode(), recovered[start:end])
            recovered = recovered[:start] + recovered[end:]
        self.assertEqual(recovered, self.raw)

    def test_existing_mutation_or_overlap_rejected(self):
        bad = self.raw.replace(b"1" * 64, b"2" * 64, 1)
        with self.assertRaisesRegex(ValueError, "original input"):
            insert_exact(bad, self.prior, self.delta)
        with self.assertRaisesRegex(ValueError, "overlap"):
            insert_exact(self.raw, self.prior, self.prior)

    def test_names_and_declared_policy_rejected(self):
        c, _ = next(iter(self.delta))
        with self.assertRaisesRegex(ValueError, "Unsafe literal"):
            insert_exact(self.raw, self.prior, {(c, "a\".pom"): "a" * 64})
        for k, v in (("verify", "false"), ("signature", "true")):
            with self.subTest(k=k), self.assertRaisesRegex(ValueError, "settings differ"):
                index(xml(component("g", "a", "v"), **{k: v}))

    def test_frozen_hash_and_count_rejected(self):
        with self.assertRaisesRegex(ValueError, "digest differs"):
            approved_xml(self.raw)
        with patch("approved_poms.FROZEN", digest(self.raw)):
            with self.assertRaisesRegex(ValueError, "count differs"):
                approved_xml(self.raw)

    def test_real_shape_357_plus_two(self):
        raw = xml(*(component(*c.split(":")) for c, _ in APPROVED),
                  *(component("test.local", "m" + str(i), "1") for i in range(355)))
        baseline = index(raw)
        self.assertEqual(len(baseline), 357)
        with patch("approved_poms.FROZEN", digest(raw)):
            updated = index(approved_xml(raw))
        self.assertEqual(updated, baseline | self.delta)

    def test_isolated_pin_refuses_changed_and_missing_files(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            target = root / "gradle.lockfile"
            manifest = {"gradle.lockfile": digest(b"original")}
            with self.assertRaises(ValueError):
                prove(root, manifest)
            target.write_bytes(b"original")
            prove(root, manifest)
            target.write_bytes(b"mutated")
            with self.assertRaises(ValueError):
                prove(root, manifest)


if __name__ == "__main__":
    unittest.main()
