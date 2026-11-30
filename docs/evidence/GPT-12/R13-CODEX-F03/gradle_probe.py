"""Run an inert Gradle probe inside a loopback-only Linux network namespace."""

import io
import json
import os
from pathlib import Path
import socket
import subprocess
from tempfile import TemporaryDirectory
import zipfile

from projection import load, save, sha
from sealed_guard import SealedGuard, service


DIST = "4f2135b741f272acc88c168a52202a0a63fceee0cd61ee753da79694cd2b1e4b"
CONTEXT = {"settings-impl": "SETTINGS", "project-impl": "PLUGIN", "classpath-only": "BUILDSCRIPT",
           "detached-only": "DETACHED", "task-only": "TASK"}
GROUP = "audit.bound"


def pom(group, name, inner=""):
    return (f'<project xmlns="http://maven.apache.org/POM/4.0.0"><modelVersion>4.0.0</modelVersion>'
            f"<groupId>{group}</groupId><artifactId>{name}</artifactId><version>1</version>{inner}</project>").encode()


def jar(content):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in content.items():
            z.writestr(name, data)
    return buf.getvalue()


def prepare(temp, gradle):
    src = temp / "Observe.java"
    src.write_text("""package audit.bound;
import org.gradle.api.Plugin;
import org.gradle.api.Project;
public final class Observe implements Plugin<Object> {
    public void apply(Object target) {
        System.out.println("R13_CONSUMED " + (target instanceof Project ? "PLUGIN" : "SETTINGS"));
    }
}
""", encoding="utf8")
    classes = temp / "classes"
    classes.mkdir()
    subprocess.run(["javac", "-cp", f"{gradle}/lib/*:{gradle}/lib/plugins/*", "-d", str(classes), str(src)],
                   check=True, timeout=25)
    plugin = (classes / "audit/bound/Observe.class").read_bytes()
    bodies, artifacts, required = {}, {}, set()
    routes = {}

    def add(group, name, ext, data, need=True):
        filename = f"{name}-1.{ext}"
        path = f"/central/{group.replace('.', '/')}/{name}/1/{filename}"
        bodies[path] = data
        artifacts[path] = group, name, filename
        if need:
            required.add(path)
        return path

    negatives = []
    for plugin_id, artifact in [("audit.guard.settings", "settings-impl"), ("audit.guard.project", "project-impl")]:
        marker = plugin_id + ".gradle.plugin"
        dependency = f"<packaging>pom</packaging><dependencies><dependency><groupId>{GROUP}</groupId>" \
                     f"<artifactId>{artifact}</artifactId><version>1</version></dependency></dependencies>"
        marker_path = add(plugin_id, marker, "pom", pom(plugin_id, marker, dependency))
        for method in ("HEAD", "GET"):
            negatives.append((method, marker_path.replace("/central/", "/google/", 1), 404,
                              "Fixture: marker only published in central"))
            negatives.append((method, marker_path.removesuffix(".pom") + ".jar", 404,
                              "Fixture: Maven marker has pom packaging and no JAR; observed Settings probe"))
        routes[plugin_id] = marker_path
        project_pom = add(GROUP, artifact, "pom", pom(GROUP, artifact))
        for method in ("HEAD", "GET"):
            negatives.append((method, project_pom.replace("/central/", "/google/", 1), 404,
                              "Fixture: implementation only published in central"))
        add(GROUP, artifact, "jar", jar({"audit/bound/Observe.class": plugin,
                "META-INF/gradle-plugins/" + plugin_id + ".properties": b"implementation-class=audit.bound.Observe\n"}))
    for n in ("classpath-only", "detached-only", "task-only", "never-requested"):
        add(GROUP, n, "pom", pom(GROUP, n), need=n != "never-requested")
        add(GROUP, n, "jar", jar({"inert.txt": n.encode()}), need=n != "never-requested")
    guard = SealedGuard([(p, sha(v)) for p, v in bodies.items()], bodies.items(), negatives, required)
    return guard, bodies, artifacts


def scripts(work, endpoint, nonce, bodies, artifacts):
    repo = f'{endpoint}/{nonce}'
    maven = lambda tag: f'maven {{ url = uri("{repo}/{tag}"); allowInsecureProtocol = true }}'
    (work / "settings.gradle").write_text(f"""
pluginManagement {{ repositories {{ {maven('google')}; {maven('central')} }} }}
plugins {{ id 'audit.guard.settings' version '1' }}
rootProject.name = 'r13-inert'
dependencyResolutionManagement {{
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {{ {maven('central')} }}
}}
""", encoding="utf8")
    (work / "build.gradle").write_text(f"""
buildscript {{
    repositories {{ {maven('central')} }}
    dependencies {{ classpath 'audit.bound:classpath-only:1' }}
}}
plugins {{ id 'audit.guard.project' version '1' }}
def taskInput = configurations.create('taskInput') {{ canBeResolved = true; canBeConsumed = false }}
dependencies.add('taskInput', 'audit.bound:task-only:1')
tasks.register('observe') {{
    doLast {{
        assert buildscript.configurations.classpath.files.any {{ it.name == 'classpath-only-1.jar' }}
        println 'R13_CONSUMED BUILDSCRIPT'
        def d = configurations.detachedConfiguration(dependencies.create('audit.bound:detached-only:1'))
        assert d.singleFile.name == 'detached-only-1.jar'
        println 'R13_CONSUMED DETACHED'
        assert taskInput.singleFile.name == 'task-only-1.jar'
        println 'R13_CONSUMED TASK'
        try {{
            def s = new Socket()
            s.connect(new InetSocketAddress('192.0.2.1', 443), 1000)
            s.close()
        }} catch (java.net.SocketException expected) {{
            println ('R13_EGRESS_DENIED ' + expected.class.simpleName + ': ' + expected.message)
            return
        }}
        throw new GradleException('Fixture egress was not blocked by the namespace')
    }}
}}
""", encoding="utf8")
    out = work / "gradle"
    out.mkdir()
    grouped = {}
    for path, raw in bodies.items():
        group, name, filename = artifacts[path]
        grouped.setdefault((group, name), {})[filename] = sha(raw)
    xml = ['<verification-metadata xmlns="https://schema.gradle.org/dependency-verification">',
           "<configuration><verify-metadata>true</verify-metadata><verify-signatures>false</verify-signatures></configuration>",
           "<components>"]
    for (group, name), files in sorted(grouped.items()):
        xml.append(f'<component group="{group}" name="{name}" version="1">')
        for n, digest in files.items():
            xml.append(f'<artifact name="{n}"><sha256 value="{digest}"/></artifact>')
        xml.append("</component>")
    (out / "verification-metadata.xml").write_text("\n".join(xml + ["</components></verification-metadata>"]), encoding="utf8")


def check_namespace():
    current = os.readlink("/proc/self/ns/net")
    if os.geteuid() != 0 or current == os.environ["HOST_NETNS"]:
        raise ValueError("Execution is not under a separate privileged supervisor namespace")
    links = load(subprocess.check_output(["ip", "-j", "link", "show"]))
    routes = load(subprocess.check_output(["ip", "-j", "route", "show"]))
    if [x["ifname"] for x in links] != ["lo"] or routes:
        raise ValueError("Non-loopback interface or external route exists")
    with socket.socket() as s:
        s.settimeout(1)
        status = s.connect_ex(("192.0.2.1", 443))
    if not status:
        raise ValueError("Isolation control reached outside namespace")
    return {"namespace": current, "original": os.environ["HOST_NETNS"], "interfaces": ["lo"],
            "external_routes": routes, "socket_errno": status}


def main():
    evidence = Path(os.environ["R13_OUTPUT"])
    signed, gradle = Path(os.environ["SIGNED_INPUT"]), Path(os.environ["GRADLE_EXTRACTED"])
    signing = load((evidence / "result.json").read_bytes())
    if (sha((signed / "gradle-9.9.3-bin.zip").read_bytes()) != DIST
            or signing.get("distribution_signature") != "VALID_PINNED_SIGNER"
            or signing.get("negative_signature") != "REJECTED"):
        raise ValueError("No verified Gradle")
    isolation = check_namespace()
    uid, gid = int(os.environ["PROBE_UID"]), int(os.environ["PROBE_GID"])
    if uid == 0 or gid == 0:
        raise ValueError("Gradle consumer must be unprivileged")
    with TemporaryDirectory(prefix="r13-protected-") as td:
        temp = Path(td)
        temp.chmod(0o711)
        work, private = temp / "project", temp / "consumer"
        work.mkdir(mode=0o755)
        # Gradle 9.9.3 needs a writable project directory. The sticky bit protects root-owned inputs.
        os.chown(work, 0, gid)
        work.chmod(0o1775)
        private.mkdir(mode=0o700)
        os.chown(private, uid, gid)
        guard, bodies, artifacts = prepare(temp, gradle)
        trace_folder = private / "trace"
        trace_folder.mkdir()
        os.chown(trace_folder, uid, gid)
        log = evidence / "neutral-gradle.log"
        env = {"PATH": "/usr/bin:/bin", "JAVA_HOME": os.environ["JAVA_HOME"], "HOME": str(private),
               "GRADLE_USER_HOME": str(private / "gradle-home"), "LANG": "C.UTF-8"}
        with service(guard) as endpoint:
            scripts(work, endpoint, guard.session, bodies, artifacts)
            argv = [str(gradle / "bin/gradle"), "-Dorg.gradle.internal.operations.trace.dir=" + str(trace_folder),
                    "-Dorg.gradle.internal.operations.trace.tree=false", "-p", str(work), "--project-cache-dir",
                    str(private / "project-cache"), "--no-daemon", "--no-parallel", "--console=plain",
                    "--no-build-cache", "--no-configuration-cache", "--dependency-verification=strict", "observe"]
            with log.open("wb") as stream:
                proc = subprocess.Popen(argv, cwd=work, env=env, user=uid, group=gid,
                                        extra_groups=[], stdout=stream, stderr=subprocess.STDOUT)
                rc = proc.wait(timeout=180)
        save(evidence / "neutral-attempt.json", {"exit": rc, "pid": proc.pid, "argv": argv,
            "isolation": isolation, "events": guard._events})
        attempts = sorted(trace_folder.glob("*.jsonl"))
        if len(attempts) == 1 and attempts[0].is_file():
            (evidence / "neutral-trace.jsonl").write_bytes(attempts[0].read_bytes())
        logs = log.read_text(encoding="utf8")
        print("GPT12_R13_NEUTRAL_PROCESS " + json.dumps({"exit": rc, "isolation": isolation,
              "log_tail": logs.splitlines()[-50:], "events": guard._events}, sort_keys=True), flush=True)
        if rc:
            raise ValueError("Neutral Gradle assertion did not pass; preserve raw evidence")
        observed = [v.split()[-1] for v in logs.splitlines() if v.startswith("R13_CONSUMED ")]
        if set(observed) != set(CONTEXT.values()) or "R13_EGRESS_DENIED " not in logs:
            raise ValueError("Missing actual consumer-path or JVM egress evidence")
        traces = sorted(trace_folder.glob("*.jsonl"))
        trace, = traces
        raw = trace.read_bytes()
        cached = []
        home = private / "gradle-home" / "caches" / "modules-2" / "files-2.1"
        for path, (group, name, filename) in artifacts.items():
            for record in (home / group / name / "1").glob("*/" + filename):
                if record.resolve() != record.absolute():
                    raise ValueError("Aliased cache entry")
                cached.append((path, record.read_bytes()))
        receipt = guard.finalize(trace=raw, cache=cached, process={"exit": rc, "pid": proc.pid, "argv": argv},
                                 expected_endpoint=endpoint)
        guard.validate(receipt)
        result = {"isolation": isolation, "contexts": observed, "command_exit": rc,
                  "enumerated_misses": sum(e["reason"] == "ENUMERATED_MISS" for e in receipt["body"]["events"]),
                  "used": len(receipt["body"]["used"]), "available": len(receipt["body"]["available"]),
                  "trace_sha256": receipt["body"]["trace_sha256"], "product_executed": False}
        save(evidence / "neutral-sealed-receipt.json", receipt)
        save(evidence / "neutral-summary.json", result)
        print("GPT12_R13_PROBE " + json.dumps(result, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
