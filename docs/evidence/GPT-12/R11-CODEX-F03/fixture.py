"""Measure selected metadata and Strict enforcement using inert Maven files."""

import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import zipfile

from capture import digest, save


VERSION = "9.9.3"
DIST = "4f2135b741f272acc88c168a52202a0a63fceee0cd61ee753da79694cd2b1e4b"
GROUP = "audit.r11"
MARKER = "<!-- do_not_remove: published-with-gradle-metadata -->"
PA = "<parent><groupId>audit.r11</groupId><artifactId>parent</artifactId><version>1</version></parent>"
CASES = {
    "redirect": ("redirect", None, "module-child"),
    "module-tamper": ("redirect", "module", "REJECT:target-1.module"),
    "retained-marker-pom-altered": ("redirect", "marker-pom", "OBSERVE"),
    "module-absent-pinned-pom": ("absent", None, "pom-child"),
    "module-absent-missing-pom-pin": ("absent", "omit-pom", "REJECT:target-1.pom"),
    "marker-removed-pinned-pom": ("no-marker", None, "pom-child"),
    "marker-removed-pom-tamper": ("no-marker", "pom", "REJECT:target-1.pom"),
    "parent-bom-positive": ("parent-bom", None, "managed:7"),
    "parent-missing-pin": ("parent-bom", "omit-parent", "OBSERVE"),
    "bom-missing-pin": ("parent-bom", "omit-bom", "OBSERVE"),
    "redirect-with-parent-bom": ("redirect-parent-bom", "omit-parent-bom", "OBSERVE"),
}


def dep(name, version=None):
    v = f"<version>{version}</version>" if version else ""
    return f"<dependency><groupId>{GROUP}</groupId><artifactId>{name}</artifactId>{v}</dependency>"


def pom(name, version="1", body="", marker=False, parent="", packaging="jar"):
    return (f'<project xmlns="http://maven.apache.org/POM/4.0.0">'
            f'<modelVersion>4.0.0</modelVersion>{MARKER if marker else ""}{parent}'
            f'<groupId>{GROUP}</groupId><artifactId>{name}</artifactId><version>{version}</version>'
            f'<packaging>{packaging}</packaging>{body}</project>').encode()


def setup(root, style, fault):
    repo = root / "repository"
    items = {}

    def put(name, suffix, data, v="1", pin=True):
        folder = repo / "audit/r11" / name / v
        folder.mkdir(parents=True, exist_ok=True)
        file = folder / f"{name}-{v}.{suffix}"
        file.write_bytes(data)
        if pin:
            items.setdefault((name, v), {})[file.name] = digest(data)
        return file

    jar = io.BytesIO()
    with zipfile.ZipFile(jar, "w") as z:
        z.writestr("fixture.txt", "Inert metadata selection fixture.")
    jar = jar.getvalue()
    parent_bom = style.endswith("parent-bom")
    redirect = style in {"redirect", "absent", "redirect-parent-bom"}
    for name, v in [("pom-child", "1"), ("module-child", "1"), ("managed", "7")]:
        put(name, "jar", jar, v)
        put(name, "pom", pom(name, v), v)
    if parent_bom:
        import_bom = dep("bom", "${bom.version}").replace("</dependency>", "<type>pom</type><scope>import</scope></dependency>")
        put("parent", "pom", pom("parent", packaging="pom",
                                body="<properties><bom.version>1</bom.version></properties>"),
            pin=fault not in {"omit-parent", "omit-parent-bom"})
        put("bom", "pom", pom("bom", packaging="pom",
                             body=f"<dependencyManagement><dependencies>{dep('managed', '7')}</dependencies></dependencyManagement>"),
            pin=fault not in {"omit-bom", "omit-parent-bom"})
        body = f"<dependencyManagement><dependencies>{import_bom}</dependencies></dependencyManagement><dependencies>{dep('managed')}</dependencies>"
    else:
        body = f"<dependencies>{dep('pom-child', '1')}</dependencies>"
    target = put("target", "pom", pom("target", body=body, marker=redirect, parent=PA if parent_bom else ""),
                 pin=(not redirect or style == "absent") and fault != "omit-pom")
    put("target", "jar", jar)
    if style != "absent":
        mod = put("target", "module", json.dumps({
            "formatVersion": "1.1", "component": {"group": GROUP, "module": "target", "version": "1"},
            "variants": [{"name": "runtimeFromModule", "attributes": {"org.gradle.usage": "java-runtime",
                         "org.gradle.category": "library"}, "files": [{"name": "target-1.jar", "url": "target-1.jar"}],
                         "dependencies": [{"group": GROUP, "module": "module-child", "version": {"requires": "1"}}]}],
        }).encode())
        if fault == "module":
            mod.write_bytes(mod.read_bytes() + b"\n")
    if fault in {"pom", "marker-pom"}:
        target.write_bytes(target.read_bytes().replace(b"</project>", b"<description>Changed inert fixture</description></project>"))
    config = root / "gradle"
    config.mkdir()
    t = ['<?xml version="1.0" encoding="UTF-8"?>',
         '<verification-metadata xmlns="https://schema.gradle.org/dependency-verification">',
         '<configuration><verify-metadata>true</verify-metadata><verify-signatures>false</verify-signatures></configuration>',
         '<components>']
    for (name, v), files in sorted(items.items()):
        t.append(f'<component group="{GROUP}" name="{name}" version="{v}">')
        for file, sha in sorted(files.items()):
            t.append(f'<artifact name="{file}"><sha256 value="{sha}" origin="inert fixture"/></artifact>')
        t.append("</component>")
    (config / "verification-metadata.xml").write_text("\n".join(t + ["</components></verification-metadata>"]), encoding="utf-8")
    (root / "settings.gradle").write_text("rootProject.name = 'r11-fixture'\n", encoding="utf-8")
    (root / "build.gradle").write_text("""
repositories { maven { url = uri("repository") } }
configurations {
    probe {
        canBeResolved = true
        canBeConsumed = false
        attributes { attribute(Usage.USAGE_ATTRIBUTE, objects.named(Usage, Usage.JAVA_RUNTIME)) }
    }
}
dependencies { probe "audit.r11:target:1" }
tasks.register("probe") {
    doLast {
        configurations.probe.files.each { println("R11_FILE " + it.name) }
        configurations.probe.incoming.resolutionResult.allComponents.each {
            println("R11_COMPONENT " + it.id.displayName + " " + it.variants*.displayName)
        }
    }
}
""", encoding="utf-8")


def run(out, signed):
    dist = signed / f"gradle-{VERSION}-bin.zip"
    receipt = json.loads((out / "result.json").read_bytes())
    if digest(dist.read_bytes()) != DIST or receipt.get("distribution_signature") != "VALID_PINNED_SIGNER" or receipt.get("negative_signature") != "REJECTED":
        raise ValueError("Signed Gradle receipt or bytes differ")
    wanted = out / "redirect-fixture"
    wanted.mkdir()
    rows = {}
    with tempfile.TemporaryDirectory(prefix="r11-fixture-") as tmp:
        temp = Path(tmp)
        subprocess.run(["unzip", "-q", str(dist), "-d", tmp], check=True, timeout=60)
        exe = temp / f"gradle-{VERSION}/bin/gradle"
        env = {k: os.environ[k] for k in ("PATH", "JAVA_HOME", "USER", "LANG") if k in os.environ}
        (temp / "home").mkdir()
        env.update(HOME=str(temp / "home"), GRADLE_USER_HOME=str(temp / "gradle-home"))
        for name, (style, fault, expected) in CASES.items():
            root = wanted / name
            root.mkdir()
            setup(root, style, fault)
            argv = [str(exe), "--no-daemon", "--offline", "--console=plain", "--no-build-cache",
                    "--no-configuration-cache", "--dependency-verification=strict", "-p", str(root), "probe"]
            with (root / "gradle.log").open("wb") as log:
                try:
                    rc = subprocess.run(argv, cwd=root, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=180).returncode
                except subprocess.TimeoutExpired:
                    rc = 124
            output = (root / "gradle.log").read_text(encoding="utf-8", errors="replace")
            graph = [l for l in output.splitlines() if l.startswith("R11_COMPONENT ")]
            errors = [l.strip() for l in output.splitlines() if "checksum" in l.lower() or "verification failed" in l.lower()]
            if expected.startswith("REJECT:"):
                ok = rc == 1 and "Dependency verification failed" in output and any(expected.split(":")[1] in l for l in errors)
            elif expected == "OBSERVE":
                ok = (rc == 0 and bool(graph)) or (rc == 1 and "Dependency verification failed" in output and bool(errors))
            else:
                selected = "audit.r11:" + (expected if ":" in expected else expected + ":1")
                other = "audit.r11:" + ("pom-child" if expected == "module-child" else "module-child")
                ok = rc == 0 and any(selected in l for l in graph) and not any(other in l for l in graph)
            rows[name] = {"argv": argv, "exit": rc, "expected": expected, "assertion": ok,
                          "graph": graph, "verification_lines": errors, "log_sha256": digest((root / "gradle.log").read_bytes())}
            save(out / "redirect-fixture.json", rows)
            print("GPT12_R11_FIXTURE " + json.dumps({name: rows[name]}, sort_keys=True), flush=True)
    if not all(r["assertion"] for r in rows.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    run(Path(os.environ["EVIDENCE"]), Path(os.environ["SIGNED_INPUT"]))
