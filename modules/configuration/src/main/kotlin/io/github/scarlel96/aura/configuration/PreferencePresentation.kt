package io.github.scarlel96.aura.configuration

/** Read-only labels for requested settings. No device or runtime approval. */
object PreferencePresentation {
    enum class NextAction { NONE, REFRESH, CORRECT_INPUT, RECONNECT, SUPPORT }
    data class RequestedLabels(val theme: String, val quality: String, val highContrast: String,
        val reducedMotion: String, val locale: String, val hourFormat: String)
    data class Notice(val outcome: PreferenceSync.Outcome, val text: String, val nextAction: NextAction)
    data class Screen(val revision: Long, val requested: RequestedLabels?, val requestedLabel: String,
        val effectiveLabel: String, val notice: Notice?)

    /** Supply the current snapshot and the original decision from the same coordinator. */
    fun describe(snapshot: PreferenceSync.Snapshot, decision: PreferenceSync.Decision?,
        language: UserPreferences.Locale): Screen {
        val ko = language == UserPreferences.Locale.KO_KR
        fun text(en: String, kr: String) = if (ko) kr else en
        val requested = snapshot.preferences?.let { p ->
            fun flag(on: Boolean) = if (on) text("On", "켜짐") else text("Off", "꺼짐")
            val theme = when (p.theme) {
                UserPreferences.Theme.SIGNATURE -> "Signature"
                UserPreferences.Theme.TITANIUM -> "Titanium"
                UserPreferences.Theme.CRYSTAL -> "Crystal"
                UserPreferences.Theme.ULTRA -> "Ultra"
                UserPreferences.Theme.OBSIDIAN -> "Obsidian"
                UserPreferences.Theme.CHRONOGRAPH -> "Chronograph"
                UserPreferences.Theme.AURORA -> "Aurora"
                UserPreferences.Theme.NIGHT_VISION -> "Night Vision"
            }
            val quality = when (p.quality) {
                UserPreferences.Quality.ULTRA -> text("Ultra", "울트라")
                UserPreferences.Quality.BALANCED -> text("Balanced", "균형")
                UserPreferences.Quality.ECO -> text("Eco", "절전")
            }
            RequestedLabels(theme, quality, flag(p.highContrast), flag(p.reducedMotion),
                when (p.locale) {
                    UserPreferences.Locale.KO_KR -> text("Korean", "한국어")
                    UserPreferences.Locale.EN_US -> text("English", "영어")
                }, when (p.hourFormat) {
                    UserPreferences.HourFormat.H12 -> text("12-hour", "12시간제")
                    UserPreferences.HourFormat.H24 -> text("24-hour", "24시간제")
                })
        }
        val notice = decision?.takeIf { it.retained === snapshot }?.let { d ->
            fun notice(en: String, kr: String, action: NextAction) = Notice(d.outcome, text(en, kr), action)
            when (d.outcome) {
                PreferenceSync.Outcome.APPLIED -> notice("Request accepted", "설정 요청 수락", NextAction.NONE)
                PreferenceSync.Outcome.UNCHANGED -> notice("No change to requested settings", "요청 설정 변경 없음", NextAction.NONE)
                PreferenceSync.Outcome.STALE -> notice("Settings changed. Refresh before editing.", "설정이 변경되었습니다. 새로 고친 후 수정하십시오.", NextAction.REFRESH)
                PreferenceSync.Outcome.AHEAD -> notice("Revision is ahead. Refresh settings.", "요청 버전이 앞서 있습니다. 설정을 새로 고치십시오.", NextAction.REFRESH)
                PreferenceSync.Outcome.INVALID_REVISION -> notice("Invalid revision. Refresh settings.", "잘못된 버전입니다. 설정을 새로 고치십시오.", NextAction.REFRESH)
                PreferenceSync.Outcome.INVALID_INPUT -> when (d.rejection) {
                    PreferenceContract.Rejection.UNSUPPORTED_VERSION -> notice("Unsupported settings version", "지원하지 않는 설정 버전", NextAction.CORRECT_INPUT)
                    PreferenceContract.Rejection.INVALID_FIELDS -> notice("Invalid settings fields", "잘못된 설정 항목", NextAction.CORRECT_INPUT)
                    PreferenceContract.Rejection.INVALID_VALUE, null -> notice("Invalid settings input", "잘못된 설정 입력", NextAction.CORRECT_INPUT)
                }
                PreferenceSync.Outcome.SESSION_REJECTED -> notice("Connection session rejected. Reconnect.", "연결 세션이 거절되었습니다. 다시 연결하십시오.", NextAction.RECONNECT)
                PreferenceSync.Outcome.EXHAUSTED -> notice("Revision limit reached. Contact support.", "설정 버전 한도에 도달했습니다. 지원을 요청하십시오.", NextAction.SUPPORT)
            }
        }
        return Screen(snapshot.revision, requested,
            if (requested == null) text("No accepted requested settings", "수락된 요청 설정 없음")
            else text("Requested settings", "요청 설정"),
            text("Effective device settings not verified", "실제 기기 적용 설정 미확인"), notice)
    }
}
