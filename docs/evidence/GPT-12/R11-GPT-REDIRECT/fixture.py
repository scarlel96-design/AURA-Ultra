"""Exercise actual Gradle metadata selection in a disposable loopback repository."""
import hashlib
import http.server
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import zipfile
import xml.etree.ElementTree as ET

SHA = "4f2135b741f272acc88c168a52202a0a63fceee0cd61ee753da79694cd2b1e4b"
NS = "https://schema.gradle.org/dependency-verification"
GROUP = "fixture.redirect"
VERSION = "1"
MARKER = "<!-- do_not_remove: published-with-gradle-metadata -->"
NAMES = ("probe", "pomdep", "moduledep", "parent", "bom")
CASES = [
    ("01_redirect_unpinned_pom", {}, "moduledep"),
    ("02_tampered_module", {"tamper_module": True}, "REJECT_MODULE"),
    ("03_missing_module_unpinned_pom", {"missing_module": True}, "OBSERVE"),
    ("04_removed_marker_unpinned_pom", {"remove_marker": True}, "OBSERVE"),
    ("05_missing_module_pinned_pom", {"missing_module": True, "pin_pom": True}, "pomdep"),
    ("06_tampered_fallback_pom", {"missing_module": True, "pin_pom": True, "tamper_pom": True}, "REJECT_POM"),
    ("07_tampered_redirect_pom", {"tamper_pom": True}, "OBSERVE"),
    ("08_tampered_parent_redirect", {"tamper_parent": True}, "OBSERVE"),
    ("09_tampered_bom_redirect", {"tamper_bom": True}, "OBSERVE"),
    ("10_tampered_bom_fallback", {"missing_module": True, "pin_pom": True, "tamper_bom": True}, "OBSERVE"),
]

def digest(data):
    return hashlib.sha256(data).hexdigest()

def dump(path, value):
    path.write_text(json.dumps(value, sort_keys=True, indent=2) + "\n", encoding="utf-8")

def jar(name):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr(zipfile.ZipInfo("fixture.txt"), name)
    return out.getvalue()

def dep(name, version=None, scope=None, kind=None):
    return ("<dependency><groupId>" + GROUP + "</groupId><artifactId>" + name + "</artifactId>"
            + ("<version>" + version + "</version>" if version else "")
            + ("<type>" + kind + "</type>" if kind else "")
            + ("<scope>" + scope + "</scope>" if scope else "") + "</dependency>")

def pom(name, extra="", marker=False):
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<project xmlns="http://maven.apache.org/POM/4.0.0">'
            + (MARKER if marker else "")
            + "<modelVersion>4.0.0</modelVersion><groupId>" + GROUP + "</groupId><artifactId>"
            + name + "</artifactId><version>1</version>" + extra + "</project>\n").encode()

def original():
    result = {}
    for name in ("probe", "pomdep", "moduledep"):
        result[name, name + "-1.jar"] = jar(name)
    for name in ("pomdep", "moduledep"):
        result[name, name + "-1.pom"] = pom(name)
    result["parent", "parent-1.pom"] = pom("parent", "<packaging>pom</packaging><properties><bom.version>1</bom.version></properties>")
    result["bom", "bom-1.pom"] = pom("bom", "<packaging>pom</packaging><dependencyManagement><dependencies>"
                                      + dep("pomdep", "1") + "</dependencies></dependencyManagement>")
    result["probe", "probe-1.pom"] = pom("probe",
        "<parent><groupId>" + GROUP + "</groupId><artifactId>parent</artifactId><version>1</version></parent>"
        + "<dependencyManagement><dependencies>" + dep("bom", "$" + "{bom.version}", "import", "pom")
        + "</dependencies></dependencyManagement><dependencies>" + dep("pomdep") + "</dependencies>", True)
    data = result["probe", "probe-1.jar"]
    result["probe", "probe-1.module"] = (json.dumps({
        "formatVersion": "1.1",
        "component": {"group": GROUP, "module": "probe", "version": "1", "attributes": {"org.gradle.status": "release"}},
        "createdBy": {"gradle": {"version": "9.9.3"}},
        "variants": [{"name": "runtimeElements", "attributes": {"org.gradle.usage": "java-runtime",
                    "org.gradle.category": "library", "org.gradle.libraryelements": "jar"},
            "dependencies": [{"group": GROUP, "module": "moduledep", "version": {"requires": "1"}}],
            "files": [{"name": "probe-1.jar", "url": "probe-1.jar", "size": len(data),
                       "sha256": digest(data), "sha512": hashlib.sha512(data).hexdigest()}]}]
    }, sort_keys=True) + "\n").encode()
    return result

def metadata(files, pin_pom):
    root = ET.Element("verification-metadata", xmlns=NS)
    cfg = ET.SubElement(root, "configuration")
    ET.SubElement(cfg, "verify-metadata").text = "true"
    ET.SubElement(cfg, "verify-signatures").text = "false"
    components = ET.SubElement(root, "components")
    for name in sorted(NAMES):
        c = ET.SubElement(components, "component", group=GROUP, name=name, version=VERSION)
        for (n, filename), data in sorted(files.items()):
            if n != name or (filename == "probe-1.pom" and not pin_pom):
                continue
            a = ET.SubElement(c, "artifact", name=filename)
            ET.SubElement(a, "sha256", value=digest(data))
    ET.indent(root)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)

def case(gradle, root, out, label, options, expected):
    work = root / label
    repo = work / "repo"
    project = work / "project"
    home = work / "home"
    evidence = out / label
    evidence.mkdir()
    project.mkdir(parents=True)
    home.mkdir()
    files = original()
    pins = metadata(files, options.get("pin_pom", False))
    changed = dict(files)
    if options.get("missing_module"):
        del changed["probe", "probe-1.module"]
    if options.get("remove_marker"):
        changed["probe", "probe-1.pom"] = changed["probe", "probe-1.pom"].replace(MARKER.encode(), b"")
    if options.get("tamper_module"):
        changed["probe", "probe-1.module"] += b"\n"
    if options.get("tamper_pom"):
        changed["probe", "probe-1.pom"] += b"\n<!-- altered fixture -->\n"
    if options.get("tamper_parent"):
        changed["parent", "parent-1.pom"] += b"\n<!-- altered fixture -->\n"
    if options.get("tamper_bom"):
        changed["bom", "bom-1.pom"] += b"\n<!-- altered fixture -->\n"
    for (n, f), data in changed.items():
        target = repo / GROUP.replace(".", "/") / n / VERSION / f
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    (project / "gradle").mkdir()
    (project / "gradle/verification-metadata.xml").write_bytes(pins)
    (project / "settings.gradle").write_text("rootProject.name = 'redirect-fixture'\n", encoding="utf-8")
    requests = []
    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(repo), **kwargs)
        def log_request(self, code="-", size="-"):
            requests.append({"method": self.command, "path": self.path, "status": str(code)})
        def log_message(self, *_args):
            pass
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    (project / "build.gradle").write_text(
        "repositories { maven { url = uri('http://127.0.0.1:" + str(port) + "/'); allowInsecureProtocol = true } }\n"
        "configurations { probe { canBeConsumed = false; canBeResolved = true; attributes { attribute(Usage.USAGE_ATTRIBUTE, objects.named(Usage, Usage.JAVA_RUNTIME)) } } }\n"
        "dependencies { probe 'fixture.redirect:probe:1' }\n"
        "tasks.register('resolveProbe') { doLast {\n"
        "  def ids = configurations.probe.incoming.resolutionResult.allComponents.collect { it.id.displayName }.sort()\n"
        "  println('FIXTURE_GRAPH=' + groovy.json.JsonOutput.toJson(ids))\n"
        "  def fs = configurations.probe.files.collect { it.name }.sort()\n"
        "  println('FIXTURE_FILES=' + groovy.json.JsonOutput.toJson(fs))\n"
        "} }\n", encoding="utf-8")
    cmd = [str(gradle), "--no-daemon", "--console=plain", "--no-parallel", "--max-workers=2",
           "--dependency-verification=strict", "--gradle-user-home", str(home), "resolveProbe"]
    env = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "JAVA_HOME", "LANG", "LC_ALL", "TMPDIR")}
    try:
        result = subprocess.run(cmd, cwd=project, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=100)
        output = result.stdout
        rc = result.returncode
    except subprocess.TimeoutExpired as err:
        output = (err.stdout or b"") + b"\nFIXTURE TIMEOUT\n"
        rc = 124
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
    (evidence / "gradle.log").write_bytes(output)
    shutil.copytree(repo, evidence / "repository")
    for f in ("settings.gradle", "build.gradle", "gradle/verification-metadata.xml"):
        target = evidence / f
        target.parent.mkdir(exist_ok=True)
        shutil.copy2(project / f, target)
    for f in project.rglob("dependency-verification-report.html"):
        shutil.copy2(f, evidence / "verification-report.html")
        break
    dump(evidence / "requests.json", requests)
    lines = output.decode("utf-8", errors="replace").splitlines()
    graph = [json.loads(l.split("=", 1)[1]) for l in lines if l.startswith("FIXTURE_GRAPH=")]
    artifacts = [json.loads(l.split("=", 1)[1]) for l in lines if l.startswith("FIXTURE_FILES=")]
    verify_failed = "Dependency verification failed" in "\n".join(lines)
    passed = None
    if expected in ("moduledep", "pomdep"):
        passed = rc == 0 and artifacts == [[expected + "-1.jar", "probe-1.jar"]]
    elif expected.startswith("REJECT_"):
        target = "probe-1.module" if expected == "REJECT_MODULE" else "probe-1.pom"
        passed = rc != 0 and verify_failed and target in "\n".join(lines)
    row = {"case": label, "options": options, "expected_control": expected, "control_pass": passed,
           "exit": rc, "graph": graph, "files": artifacts, "verification_failed": verify_failed,
           "http_requests": len(requests), "metadata_sha256": digest(pins), "argv": cmd,
           "log_sha256": digest(output)}
    dump(evidence / "receipt.json", row)
    print("GPT_R11_REDIRECT " + json.dumps(row, sort_keys=True), flush=True)
    return row

def main():
    out = Path(os.environ["EVIDENCE"]).resolve()
    dist = Path(os.environ["SIGNED_INPUT"]) / "gradle-9.9.3-bin.zip"
    receipt = json.loads((out / "result.json").read_text())
    if receipt.get("distribution_signature") != "VALID_PINNED_SIGNER" or receipt.get("negative_signature") != "REJECTED" or digest(dist.read_bytes()) != SHA:
        raise ValueError("Distribution not authenticated")
    with tempfile.TemporaryDirectory(prefix="r11-redirect-") as tmp:
        root = Path(tmp)
        subprocess.run(["unzip", "-q", str(dist), "-d", tmp], check=True, timeout=60)
        gradle = root / "gradle-9.9.3/bin/gradle"
        v = subprocess.run([str(gradle), "--version"], capture_output=True, check=True, timeout=30)
        (out / "gradle-version.log").write_bytes(v.stdout)
        if b"Gradle 9.9.3" not in v.stdout:
            raise ValueError("Unexpected version")
        results = []
        for label, options, expected in CASES:
            results.append(case(gradle, root, out, label, options, expected))
            dump(out / "fixture-summary.json", {"cases": results, "product_build": False, "trust_approved": False})
            if results[-1]["control_pass"] is False:
                raise ValueError("Required control failed; stop at " + label)

if __name__ == "__main__":
    main()
