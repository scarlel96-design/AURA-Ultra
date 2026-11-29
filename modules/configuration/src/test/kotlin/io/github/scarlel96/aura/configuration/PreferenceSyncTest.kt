package io.github.scarlel96.aura.configuration

import java.util.concurrent.CountDownLatch
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import io.github.scarlel96.aura.configuration.PreferenceSync.Outcome

private fun input(theme: String = "signature"): Map<String, Any?> = mapOf(
    "schemaVersion" to 1, "theme" to theme, "quality" to "BALANCED",
    "highContrast" to false, "reducedMotion" to true, "locale" to "ko-KR", "hourFormat" to 24)

private fun seeded(): PreferenceSync = PreferenceSync().also {
    check(it.applyLocal(0, input()).outcome == Outcome.APPLIED)
}

private fun unchanged(sync: PreferenceSync, expected: Outcome, action: () -> PreferenceSync.Decision) {
    val before = sync.snapshot()
    val result = action()
    check(result.outcome == expected) { "Expected $expected, got ${result.outcome}" }
    check(result.retained === before && sync.snapshot() === before)
}

fun main() {
    val tests = linkedMapOf<String, () -> Unit>(
        "initial" to { check(PreferenceSync().snapshot() == PreferenceSync.Snapshot(0, null)) },
        "invalid_snapshot" to {
            val p = seeded().snapshot().preferences
            for ((r, v) in listOf(-1L to p, 0L to p, 1L to null, Long.MAX_VALUE to null)) {
                check(runCatching { PreferenceSync.Snapshot(r, v) }.exceptionOrNull() is IllegalArgumentException)
            }
        },
        "local_update" to { val s = seeded(); val r = s.applyLocal(1, input("aurora")); check(r.outcome == Outcome.APPLIED && r.retained.revision == 2L && r.retained.preferences?.theme == UserPreferences.Theme.AURORA) },
        "remote_update" to { val s = seeded(); val t = s.connect(); check(s.applyRemote(t, 1, input("aurora")).outcome == Outcome.APPLIED && s.snapshot().revision == 2L) },
        "negative_base" to { val s = seeded(); unchanged(s, Outcome.INVALID_REVISION) { s.applyLocal(-1, input()) } },
        "stale_base" to { val s = seeded(); unchanged(s, Outcome.STALE) { s.applyLocal(0, input("aurora")) } },
        "future_base" to { val s = seeded(); unchanged(s, Outcome.AHEAD) { s.applyLocal(Long.MAX_VALUE, input("aurora")) } },
        "same_payload" to { val s = seeded(); unchanged(s, Outcome.UNCHANGED) { s.applyLocal(1, input()) } },
        "remote_duplicate" to { val s = seeded(); val t = s.connect(); check(s.applyRemote(t, 1, input("aurora")).outcome == Outcome.APPLIED); unchanged(s, Outcome.STALE) { s.applyRemote(t, 1, input("aurora")) }; unchanged(s, Outcome.UNCHANGED) { s.applyRemote(t, 2, input("aurora")) } },
        "local_remote_conflict" to { val s = seeded(); val t = s.connect(); check(s.applyLocal(1, input("aurora")).outcome == Outcome.APPLIED); unchanged(s, Outcome.STALE) { s.applyRemote(t, 1, input("ultra")) } },
        "remote_local_conflict" to { val s = seeded(); val t = s.connect(); check(s.applyRemote(t, 1, input("aurora")).outcome == Outcome.APPLIED); unchanged(s, Outcome.STALE) { s.applyLocal(1, input("ultra")) } },
        "invalid_input" to { val s = seeded(); val before = s.snapshot(); val r = s.applyLocal(1, input() + ("schemaVersion" to 2)); check(r.outcome == Outcome.INVALID_INPUT && r.rejection == PreferenceContract.Rejection.UNSUPPORTED_VERSION && r.retained === before && s.snapshot() === before) },
        "invalid_remote" to { val s = seeded(); val t = s.connect(); unchanged(s, Outcome.INVALID_INPUT) { s.applyRemote(t, 1, input() + ("permission" to true)) } },
        "invalid_without_baseline" to { val s = PreferenceSync(); unchanged(s, Outcome.INVALID_INPUT) { s.applyLocal(0, emptyMap()) } },
        "disconnect" to { val s = seeded(); val t = s.connect(); val before = s.snapshot(); check(s.disconnect(t) && !s.disconnect(t) && s.snapshot() === before); unchanged(s, Outcome.SESSION_REJECTED) { s.applyRemote(t, 1, input("aurora")) } },
        "reconnect" to { val s = seeded(); val a = s.connect(); val b = s.connect(); check(a !== b); unchanged(s, Outcome.SESSION_REJECTED) { s.applyRemote(a, 1, input("aurora")) }; check(s.applyRemote(b, 1, input("aurora")).outcome == Outcome.APPLIED) },
        "late_disconnect" to { val s = seeded(); val a = s.connect(); val b = s.connect(); check(!s.disconnect(a)); check(s.applyRemote(b, 1, input("aurora")).outcome == Outcome.APPLIED) },
        "foreign_session" to { val s = seeded(); s.connect(); val foreign = seeded().connect(); unchanged(s, Outcome.SESSION_REJECTED) { s.applyRemote(foreign, 1, input("aurora")) } },
        "forged_session" to { val s = seeded(); s.connect(); unchanged(s, Outcome.SESSION_REJECTED) { s.applyRemote(PreferenceSync.Session(), 1, input("aurora")) } },
        "restart" to { val s = seeded(); val a = s.connect(); val next = PreferenceSync(s.snapshot()); next.connect(); unchanged(next, Outcome.SESSION_REJECTED) { next.applyRemote(a, 1, input("aurora")) }; check(next.applyLocal(1, input("aurora")).outcome == Outcome.APPLIED) },
        "revision_ceiling" to { val p = seeded().snapshot().preferences; val s = PreferenceSync(PreferenceSync.Snapshot(Long.MAX_VALUE - 1, p)); check(s.applyLocal(Long.MAX_VALUE - 1, input("aurora")).retained.revision == Long.MAX_VALUE); unchanged(s, Outcome.EXHAUSTED) { s.applyLocal(Long.MAX_VALUE, input("ultra")) }; unchanged(s, Outcome.UNCHANGED) { s.applyLocal(Long.MAX_VALUE, input("aurora")) } },
        "mutable_input" to { val s = seeded(); val m = input("aurora").toMutableMap(); check(s.applyLocal(1, m).outcome == Outcome.APPLIED); m["theme"] = "ultra"; check(s.snapshot().preferences?.theme == UserPreferences.Theme.AURORA) },
        "competing_updates" to {
            val pool = Executors.newFixedThreadPool(2)
            try {
                repeat(500) {
                    val s = seeded(); val t = s.connect(); val start = CountDownLatch(1)
                    val a = pool.submit<PreferenceSync.Decision> { start.await(); s.applyLocal(1, input("aurora")) }
                    val b = pool.submit<PreferenceSync.Decision> { start.await(); s.applyRemote(t, 1, input("ultra")) }
                    start.countDown()
                    val results = listOf(a.get(5, TimeUnit.SECONDS), b.get(5, TimeUnit.SECONDS))
                    check(results.map { it.outcome }.toSet() == setOf(Outcome.APPLIED, Outcome.STALE))
                    check(s.snapshot().revision == 2L && s.snapshot() === results.single { it.outcome == Outcome.APPLIED }.retained)
                }
            } finally { pool.shutdownNow() }
        }
    )
    for ((name, test) in tests) { test(); println("PASS $name") }
    println("SYNC_RESULT ${tests.size} PASS")
}
