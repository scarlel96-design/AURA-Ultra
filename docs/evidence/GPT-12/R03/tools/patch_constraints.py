"""Bounded build-tool constraint experiment. Never add WFF runtime dependencies."""
import hashlib
import json
from urllib import request, error

COMMON = (
    "org.bouncycastle:bcprov-jdk18on:1.87",
    "org.bouncycastle:bcpkix-jdk18on:1.87",
    "org.bouncycastle:bcutil-jdk18on:1.87",
    "com.google.guava:guava:33.8.0-jre",
    "org.apache.commons:commons-lang3:3.18.0",
)
ROOT_TARGETS = COMMON + ("org.bitbucket.b_c:jose4j:0.9.6", "org.jdom:jdom2:2.0.6.1")
LINT_TARGETS = COMMON + ("org.apache.httpcomponents:httpclient:4.5.14", "org.apache.httpcomponents:httpmime:4.5.14")
TARGETS = tuple(sorted(set(ROOT_TARGETS) | set(LINT_TARGETS)))

def root_constraints(text):
    anchor = '        classpath("org.jetbrains.kotlin:kotlin-gradle-plugin:2.4.21")\n'
    if text.count(anchor) != 1 or "constraints {" in text:
        raise ValueError("Unexpected root candidate baseline")
    block = "        constraints {\n" + "".join(
        '            add("classpath", "' + c + '")\n' for c in ROOT_TARGETS
    ) + "        }\n"
    return text.replace(anchor, anchor + block, 1)

def lint_constraints(text):
    if text.count("    enableKotlin = false\n") != 1 or "androidLintTool" in text:
        raise ValueError("Unexpected WFF candidate baseline")
    # Stop rather than change the role of an AGP configuration.
    return text + '\nval r05Lint = configurations.getByName("androidLintTool")\n' + (
        'check(r05Lint.isCanBeDeclared) { "androidLintTool does not allow declarations" }\n'
        'dependencies {\n    constraints {\n' + "".join(
            '        add("androidLintTool", "' + c + '")\n' for c in LINT_TARGETS
        ) + "    }\n}\n"
    )

def require_exact_targets(index):
    for key, wanted in (((":", "buildscript", "classpath"), ROOT_TARGETS),
                        ((":apps:watchface", "project", "androidLintTool"), LINT_TARGETS)):
        actual = set(index[key]["modules"])
        for target in wanted:
            prefix = target.rsplit(":", 1)[0] + ":"
            selected = {c for c in actual if c.startswith(prefix)}
            if selected != {target}:
                raise ValueError("Unexpected selected target in " + str(key) + ": " + repr(sorted(selected)) + " expected " + target)
    runtime = [r for k,r in index.items() if k[0]==":apps:watchface" and k[1]=="project" and k[2].lower().endswith("runtimeclasspath")]
    if not runtime or any(r["modules"] for r in runtime):
        raise ValueError("WFF runtime graph is missing or nonempty")

def require_clean_target_scan(results):
    if set(results) != set(TARGETS) or any(v.get("status") != "NO_KNOWN_MATCH" for v in results.values()):
        raise ValueError("Target preflight OSV match, unknown or missing coordinate")

class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("Unexpected redirect")

def published_metadata():
    """Corroboration only: never treat repository metadata as approved trust."""
    opener = request.build_opener(NoRedirect())
    rows = []
    for coordinate in TARGETS:
        g,a,v = coordinate.split(":")
        base = "https://repo.maven.apache.org/maven2/" + g.replace(".", "/") + "/" + a + "/" + v + "/" + a + "-" + v
        for suffix in (".pom", ".jar.sha256", ".jar.asc"):
            url = base + suffix
            row = {"coordinate":coordinate,"url":url,"trust":"UNREVIEWED"}
            try:
                with opener.open(request.Request(url,headers={"Accept-Encoding":"identity","User-Agent":"AURA-audit/1"}),timeout=10) as response:
                    raw = response.read(262145)
                    if response.status != 200 or not raw or len(raw)>262144 or response.headers.get("Content-Encoding","identity").lower()!="identity":
                        raise ValueError("Invalid bounded response")
                    row.update(status="RETRIEVED",bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
                    if suffix==".jar.sha256":
                        value=raw.decode("ascii").strip().split()[0]
                        if len(value)==64 and all(c in "0123456789abcdefABCDEF" for c in value):
                            row["publishedJarSha256"]=value.lower()
            except error.HTTPError as exc:
                row.update(status="UNAVAILABLE",httpStatus=exc.code)
            except (OSError,ValueError,UnicodeError) as exc:
                row.update(status="UNAVAILABLE",error=type(exc).__name__)
            rows.append(row)
    return rows
