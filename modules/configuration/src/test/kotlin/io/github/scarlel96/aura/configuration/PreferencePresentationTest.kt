package io.github.scarlel96.aura.configuration

import io.github.scarlel96.aura.configuration.PreferenceSync.Outcome
import io.github.scarlel96.aura.configuration.PreferencePresentation.NextAction
import io.github.scarlel96.aura.configuration.UserPreferences.*

private fun raw(theme: String = "signature"): Map<String, Any?> = mapOf("schemaVersion" to 1,
    "theme" to theme, "quality" to "BALANCED", "highContrast" to true,
    "reducedMotion" to false, "locale" to "ko-KR", "hourFormat" to 24)
private fun seeded(): PreferenceSync = PreferenceSync().also { check(it.applyLocal(0, raw()).outcome == Outcome.APPLIED) }
private fun view(s: PreferenceSync.Snapshot, d: PreferenceSync.Decision? = null, l: Locale = Locale.EN_US) =
    PreferencePresentation.describe(s, d, l)

fun main() {
    val tests = linkedMapOf<String, () -> Unit>(
        "missing_baseline" to { for (l in Locale.values()) { val v = view(PreferenceSync().snapshot(), l = l); check(v.revision == 0L && v.requested == null && v.notice == null); check(v.requestedLabel == if (l == Locale.KO_KR) "수락된 요청 설정 없음" else "No accepted requested settings") } },
        "requested_english" to { val v = view(seeded().snapshot()); check(v.requested == PreferencePresentation.RequestedLabels("Signature", "Balanced", "On", "Off", "Korean", "24-hour")); check(v.requestedLabel == "Requested settings") },
        "requested_korean" to { val v = view(seeded().snapshot(), l = Locale.KO_KR); check(v.requested == PreferencePresentation.RequestedLabels("Signature", "균형", "켜짐", "꺼짐", "한국어", "24시간제")); check(v.requestedLabel == "요청 설정") },
        "effective_unknown" to { val s = seeded(); val d = s.applyLocal(1, raw("aurora")); check(view(s.snapshot(), d).effectiveLabel == "Effective device settings not verified"); check(view(s.snapshot(), d, Locale.KO_KR).effectiveLabel == "실제 기기 적용 설정 미확인") },
        "theme_labels" to { val expected = listOf("Signature", "Titanium", "Crystal", "Ultra", "Obsidian", "Chronograph", "Aurora", "Night Vision"); val p = seeded().snapshot().preferences!!; for ((t, label) in Theme.values().zip(expected)) for (l in Locale.values()) check(view(PreferenceSync.Snapshot(1, p.copy(theme = t)), l = l).requested?.theme == label) },
        "quality_labels" to { val p = seeded().snapshot().preferences!!; for ((q, labels) in Quality.values().zip(listOf("Ultra" to "울트라", "Balanced" to "균형", "Eco" to "절전"))) { val s = PreferenceSync.Snapshot(1, p.copy(quality = q)); check(view(s).requested?.quality == labels.first); check(view(s, l = Locale.KO_KR).requested?.quality == labels.second) } },
        "matrix" to { var n = 0; for (t in Theme.values()) for (q in Quality.values()) for (c in listOf(false,true)) for (m in listOf(false,true)) for (l in Locale.values()) for (h in HourFormat.values()) for (ui in Locale.values()) { val s = PreferenceSync.Snapshot(7, UserPreferences(t,q,c,m,l,h)); val v = view(s,l=ui); val r = checkNotNull(v.requested); val ko = ui == Locale.KO_KR; check(v.revision == 7L && v.notice == null); check(r.highContrast == if(c) (if(ko) "켜짐" else "On") else (if(ko) "꺼짐" else "Off")); check(r.reducedMotion == if(m) (if(ko) "켜짐" else "On") else (if(ko) "꺼짐" else "Off")); check(r.locale == if(l==Locale.KO_KR) (if(ko) "한국어" else "Korean") else (if(ko) "영어" else "English")); check(r.hourFormat == if(h==HourFormat.H12) (if(ko) "12시간제" else "12-hour") else (if(ko) "24시간제" else "24-hour")); n++ }; check(n == 768) },
        "all_outcomes" to { val s = seeded().snapshot(); val actions = listOf(NextAction.NONE,NextAction.NONE,NextAction.REFRESH,NextAction.REFRESH,NextAction.REFRESH,NextAction.CORRECT_INPUT,NextAction.RECONNECT,NextAction.SUPPORT); for ((o,a) in Outcome.values().zip(actions)) for(l in Locale.values()) { val n = checkNotNull(view(s,PreferenceSync.Decision(o,s),l).notice); check(n.outcome == o && n.nextAction == a && n.text.isNotBlank()) } },
        "distinct_notices" to { val s = seeded().snapshot(); for(l in Locale.values()) check(Outcome.values().map { view(s,PreferenceSync.Decision(it,s),l).notice!!.text }.toSet().size == Outcome.values().size) },
        "invalid_reasons" to { val s = seeded().snapshot(); for(l in Locale.values()) { val labels = PreferenceContract.Rejection.values().map { view(s,PreferenceSync.Decision(Outcome.INVALID_INPUT,s,it),l).notice!!.text }; check(labels.toSet().size == 3) } },
        "old_decision" to { val s = seeded(); val d = s.applyLocal(1,raw("aurora")); s.applyLocal(2,raw("ultra")); check(view(s.snapshot(),d).notice == null && view(s.snapshot(),d).requested?.theme == "Ultra") },
        "equal_foreign_snapshot" to { val s = seeded(); val other = seeded(); val d = other.applyLocal(1,raw()); check(s.snapshot() == d.retained && s.snapshot() !== d.retained); check(view(s.snapshot(),d).notice == null) },
        "actual_applied" to { val s = PreferenceSync(); val d = s.applyLocal(0,raw()); val v = view(s.snapshot(),d); check(v.notice?.text == "Request accepted" && v.notice.nextAction == NextAction.NONE && v.revision == 1L) },
        "actual_conflict" to { val s = seeded(); val d = s.applyLocal(0,raw("aurora")); val v = view(s.snapshot(),d); check(v.notice?.outcome == Outcome.STALE && v.notice.nextAction == NextAction.REFRESH && v.requested?.theme == "Signature") },
        "actual_rejected_session" to { val s = seeded(); val t = s.connect(); s.disconnect(t); val d = s.applyRemote(t,1,raw("aurora")); check(view(s.snapshot(),d).notice?.nextAction == NextAction.RECONNECT) },
        "actual_invalid_input" to { val s = seeded(); val d = s.applyLocal(1,raw() + ("schemaVersion" to 2)); check(view(s.snapshot(),d).notice?.text == "Unsupported settings version") },
        "ceiling" to { val s = PreferenceSync(PreferenceSync.Snapshot(Long.MAX_VALUE,seeded().snapshot().preferences)); val d = s.applyLocal(Long.MAX_VALUE,raw("aurora")); val v = view(s.snapshot(),d); check(v.revision == Long.MAX_VALUE && v.notice?.nextAction == NextAction.SUPPORT) },
        "no_mutation" to { val s = seeded(); val before = s.snapshot(); repeat(20) { view(before,l=Locale.KO_KR); view(before) }; check(s.snapshot() === before) }
    )
    for ((name,test) in tests) { test(); println("PASS $name") }
    println("PRESENTATION_RESULT ${tests.size} PASS")
}
