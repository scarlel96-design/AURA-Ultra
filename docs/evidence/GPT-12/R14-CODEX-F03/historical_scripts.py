"""Reconstruct two historical candidate scripts from the pinned R03 inputs."""

from trace_guard import checked


CANDIDATE_PINS = {
    "build.gradle.kts": "a60c33967a1e73fba71885abc0d2736c155b0ebed3349a95e019ded4941090d8",
    "apps/watchface/build.gradle.kts": "41468ae456fdb00541506c8f02dd9b0553ac534f1233dbd534a5e880ea23062e",
}
COMMON = (
    "org.bouncycastle:bcprov-jdk18on:1.87",
    "org.bouncycastle:bcpkix-jdk18on:1.87",
    "org.bouncycastle:bcutil-jdk18on:1.87",
    "com.google.guava:guava:33.8.0-jre",
    "org.apache.commons:commons-lang3:3.18.0",
)
ROOT_TARGETS = COMMON + ("org.bitbucket.b_c:jose4j:0.9.6", "org.jdom:jdom2:2.0.6.1")
LINT_TARGETS = COMMON + ("org.apache.httpcomponents:httpclient:4.5.14", "org.apache.httpcomponents:httpmime:4.5.14")


def candidate_scripts(base):
    root, wff = "build.gradle.kts", "apps/watchface/build.gradle.kts"
    before_root, before_wff = base[root].decode(), base[wff].decode()
    version = 'id("com.android.application") version "9.1.1"'
    checked(before_root.count(version) == 1 and before_wff.count("android {\n") == 1, "Historical transform anchor")
    root_body = ('buildscript {\n    repositories {\n        google()\n        mavenCentral()\n    }\n'
                 '    dependencies {\n        classpath("org.jetbrains.kotlin:kotlin-gradle-plugin:2.4.21")\n'
                 '        constraints {\n' + "".join('            add("classpath", "' + c + '")\n' for c in ROOT_TARGETS)
                 + '        }\n    }\n}\n\n'
                 + before_root.replace(version, 'id("com.android.application") version "9.5.3"'))
    wff_body = (before_wff.replace("android {\n", "android {\n    enableKotlin = false\n", 1)
                + '\nval r05Lint = configurations.getByName("androidLintTool")\n'
                'check(r05Lint.isCanBeDeclared) { "androidLintTool does not allow declarations" }\n'
                'dependencies {\n    constraints {\n'
                + "".join('        add("androidLintTool", "' + c + '")\n' for c in LINT_TARGETS) + '    }\n}\n')
    return {root: root_body.encode(), wff: wff_body.encode()}
