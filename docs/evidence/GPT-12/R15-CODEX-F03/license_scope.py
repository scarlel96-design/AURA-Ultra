"""Separate source-license evidence, nested notices and runtime inventory."""

import io
import zipfile

from inputs import digest, json_load, relative, require


SONATYPE = {
    "org.sonatype.oss:oss-parent:7": "https://central.sonatype.com/artifact/org.sonatype.oss/oss-parent/7",
    "org.sonatype.oss:oss-parent:9": "https://central.sonatype.com/artifact/org.sonatype.oss/oss-parent",
}


def nested_notices(raw, prefix="", depth=0, budget=None):
    if budget is None:
        budget = [128 * 1024 * 1024]
    notes = {}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names = set()
        for info in z.infolist():
            name = relative(info.filename.rstrip("/"))
            require(name not in names, "Repeated nested archive entry")
            names.add(name)
            if info.is_dir():
                continue
            label = prefix + name
            leaf = name.lower().rsplit("/", 1)[-1]
            is_notice = leaf.startswith(("notice", "license", "copying", "third-party"))
            is_nested = leaf.endswith((".jar", ".aar", ".zip"))
            if not (is_notice or is_nested):
                continue
            require(info.file_size <= budget[0], "Nested notice scan byte bound exceeded")
            body = z.read(info)
            budget[0] -= len(body)
            if is_notice:
                notes[label] = digest(body)
            if is_nested:
                require(depth < 3, "Nested notice scan depth exceeded")
                notes.update(nested_notices(body, label + "!/", depth + 1, budget))
    return notes


def catalog(corpus):
    notes, parent_licenses, failures = {}, {}, []
    for (key, filename), row in corpus.rows.items():
        source, = row["sources"]
        raw = corpus.bodies[source["route"]]
        if key in SONATYPE and filename.endswith(".pom"):
            header, boundary, _ = raw.partition(b"<project")
            require(boundary and b"Apache License Version 2.0" in header and b"Sonatype" in header,
                    "Official Sonatype header is missing from the exact archived POM")
            parent_licenses[key] = {"license": "Apache-2.0", "method": "POM comment",
                                    "reference": SONATYPE[key], "sha256": digest(raw)}
        if filename.endswith((".jar", ".aar", ".zip")):
            try:
                members = nested_notices(raw)
                if members:
                    notes[source["route"]] = members
            except (ValueError, zipfile.BadZipFile, OSError, RuntimeError) as error:
                failures.append({"path": source["route"], "reason": str(error)})
    require(parent_licenses.keys() == SONATYPE.keys(), "Sonatype parent evidence is incomplete")
    runtime, build = set(), set()
    for raw in corpus.graphs.values():
        for row in json_load(raw)["rows"]:
            target = runtime if row["project"] == ":apps:watchface" and row["scope"] == "project" and \
                row["configuration"].lower().endswith("runtimeclasspath") else build
            target.update(row["modules"])
    return {"scope": "ARCHIVED_GRAPH_AND_BUILD_INPUTS_NOT_RELEASE_SBOM", "parent_licenses": parent_licenses,
            "runtime_graph_coordinates": sorted(runtime), "non_runtime_graph_coordinates": sorted(build - runtime),
            "listed_notices": notes, "scan_errors": failures,
            "release_notice_obligations": "OPEN", "release_sbom": "NOT_ESTABLISHED"}
