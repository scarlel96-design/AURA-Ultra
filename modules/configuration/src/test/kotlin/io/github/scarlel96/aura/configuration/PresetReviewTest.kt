package io.github.scarlel96.aura.configuration

import java.util.concurrent.CountDownLatch
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import io.github.scarlel96.aura.configuration.UserPreferences.*
import io.github.scarlel96.aura.configuration.PreferenceSync.Outcome

private fun prefs(t: Theme = Theme.SIGNATURE) = UserPreferences(t, Quality.BALANCED, true, false, Locale.KO_KR, HourFormat.H24)
private fun bytes(t: Theme = Theme.SIGNATURE) = PresetCodec.encode(prefs(t))
private fun ready(r: PresetReview, b: ByteArray = bytes()) = (r.prepare(b) as PresetReview.Preparation.Ready).review
private fun complete(r: PresetReview, review: PresetReview.Review): PreferenceSync.Decision =
    ((r.confirm(review) as PresetReview.Confirmation.Completed).result as PresetCodec.Restore.Submitted).decision
private fun denied(r: PresetReview, review: PresetReview.Review, s: PreferenceSync) {
    val before = s.snapshot()
    check(r.confirm(review) == PresetReview.Confirmation.NotPending && s.snapshot() === before)
}
fun main() {
    val tests = linkedMapOf<String, () -> Unit>(
        "prepare_no_apply" to { val s = PreferenceSync(); val r = PresetReview(s); val before = s.snapshot(); val t = ready(r); check(t.baseline === before && t.proposed == prefs() && s.snapshot() === before) },
        "confirm_exact" to { val s = PreferenceSync(); val r = PresetReview(s); val t = ready(r,bytes(Theme.AURORA)); val d = complete(r,t); check(d.outcome == Outcome.APPLIED && d.retained.preferences == t.proposed && d.retained.revision == 1L) },
        "mutated_input" to { val s = PreferenceSync(); val r = PresetReview(s); val b = bytes(); val t = ready(r,b); b.fill(0); check(complete(r,t).retained.preferences == prefs()) },
        "substituted_input" to { val s = PreferenceSync(); val r = PresetReview(s); val b = bytes(); val t = ready(r,b); val replacement = bytes(Theme.AURORA); replacement.copyInto(b, endIndex = minOf(b.size,replacement.size)); check(complete(r,t).retained.preferences == prefs()) },
        "one_shot" to { val s = PreferenceSync(); val r = PresetReview(s); val t = ready(r); complete(r,t); denied(r,t,s) },
        "cancel" to { val s = PreferenceSync(); val r = PresetReview(s); val t = ready(r); check(r.cancel(t) && !r.cancel(t)); denied(r,t,s) },
        "clear" to { val s = PreferenceSync(); val r = PresetReview(s); val t = ready(r); r.clear(); denied(r,t,s) },
        "replacement" to { val s = PreferenceSync(); val r = PresetReview(s); val a = ready(r); val b = ready(r,bytes(Theme.AURORA)); denied(r,a,s); check(complete(r,b).retained.preferences == prefs(Theme.AURORA)) },
        "invalid_replacement" to { val s = PreferenceSync(); val r = PresetReview(s); val a = ready(r); check(r.prepare(byteArrayOf()) == PresetReview.Preparation.Rejected(PresetCodec.Error.SIZE)); denied(r,a,s) },
        "foreign" to { val s = PreferenceSync(); val r = PresetReview(s); val a = ready(r); val other = PresetReview(s); val b = ready(other); denied(r,b,s); check(!r.cancel(b)); check(complete(r,a).outcome == Outcome.APPLIED) },
        "forged" to { val s = PreferenceSync(); val r = PresetReview(s); val a = ready(r); val b = PresetReview.Review(a.baseline,a.proposed); denied(r,b,s); check(complete(r,a).outcome == Outcome.APPLIED) },
        "stale_revision" to { val s = PreferenceSync(); val r = PresetReview(s); val a = ready(r); PresetCodec.restoreConfirmed(s,0,bytes(Theme.AURORA)); val before = s.snapshot(); check(complete(r,a).outcome == Outcome.STALE && s.snapshot() === before); denied(r,a,s) },
        "remote_conflict" to { val s = PreferenceSync(); val r = PresetReview(s); val a = ready(r); val t = s.connect(); val d = s.applyRemote(t,0,mapOf("schemaVersion" to 1,"theme" to "aurora","quality" to "BALANCED","highContrast" to true,"reducedMotion" to false,"locale" to "ko-KR","hourFormat" to 24)); check(d.outcome == Outcome.APPLIED); check(complete(r,a).outcome == Outcome.STALE && s.snapshot() === d.retained) },
        "noop_consumed" to { val s = PreferenceSync(); PresetCodec.restoreConfirmed(s,0,bytes()); val r = PresetReview(s); val a = ready(r); val before = s.snapshot(); check(complete(r,a).outcome == Outcome.UNCHANGED && s.snapshot() === before); denied(r,a,s) },
        "ceiling_consumed" to { val s = PreferenceSync(PreferenceSync.Snapshot(Long.MAX_VALUE,prefs())); val r = PresetReview(s); val a = ready(r,bytes(Theme.AURORA)); val before = s.snapshot(); check(complete(r,a).outcome == Outcome.EXHAUSTED && s.snapshot() === before); denied(r,a,s) },
        "restart" to { val s = PreferenceSync(); val r = PresetReview(s); val a = ready(r); val next = PreferenceSync(s.snapshot()); val newReview = PresetReview(next); ready(newReview); denied(newReview,a,next) },
        "competing_confirm" to { val pool = Executors.newFixedThreadPool(2); try { repeat(500) { val s = PreferenceSync(); val r = PresetReview(s); val a = ready(r); val start = CountDownLatch(1); val jobs = List(2) { pool.submit<PresetReview.Confirmation> { start.await(); r.confirm(a) } }; start.countDown(); val out = jobs.map { it.get(5,TimeUnit.SECONDS) }; check(out.count { it is PresetReview.Confirmation.Completed } == 1 && out.count { it == PresetReview.Confirmation.NotPending } == 1 && s.snapshot().revision == 1L) } } finally { pool.shutdownNow() } },
        "competing_cancel" to { val pool = Executors.newFixedThreadPool(2); try { repeat(500) { val s = PreferenceSync(); val r = PresetReview(s); val a = ready(r); val start = CountDownLatch(1); val c = pool.submit<Boolean> { start.await(); r.cancel(a) }; val d = pool.submit<PresetReview.Confirmation> { start.await(); r.confirm(a) }; start.countDown(); val cancelled = c.get(5,TimeUnit.SECONDS); val result = d.get(5,TimeUnit.SECONDS); check(if(cancelled) result == PresetReview.Confirmation.NotPending && s.snapshot().revision == 0L else result is PresetReview.Confirmation.Completed && s.snapshot().revision == 1L) } } finally { pool.shutdownNow() } }
    )
    for ((name,test) in tests) { test(); println("PASS $name") }
    println("REVIEW_RESULT ${tests.size} PASS")
}
