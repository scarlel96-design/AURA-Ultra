package io.github.scarlel96.aura.configuration

private fun valid(): Map<String, Any?> = mapOf("schemaVersion" to 1, "theme" to "signature",
    "quality" to "BALANCED", "highContrast" to false, "reducedMotion" to true,
    "locale" to "ko-KR", "hourFormat" to 24)
private fun accepted(input: Map<String, Any?> = valid()): UserPreferences =
    (PreferenceContract.apply(input, null) as PreferenceContract.Result.Accepted).retained
private fun reject(input: Map<String, Any?>, reason: PreferenceContract.Rejection, previous: UserPreferences? = null) {
    val result = PreferenceContract.apply(input, previous) as PreferenceContract.Result.Rejected
    check(result.reason == reason && result.retained === previous)
}
fun main() {
    val old = accepted()
    val fields = PreferenceContract.Rejection.INVALID_FIELDS
    val value = PreferenceContract.Rejection.INVALID_VALUE
    val version = PreferenceContract.Rejection.UNSUPPORTED_VERSION
    val tests = linkedMapOf<String, () -> Unit>(
        "baseline" to { check(old == UserPreferences(UserPreferences.Theme.SIGNATURE, UserPreferences.Quality.BALANCED,
            false, true, UserPreferences.Locale.KO_KR, UserPreferences.HourFormat.H24)) },
        "matrix" to {
            var count = 0
            for ((t, theme) in listOf("signature", "titanium", "crystal", "ultra", "obsidian", "chronograph", "aurora", "night_vision").zip(UserPreferences.Theme.values()))
                for (quality in UserPreferences.Quality.values()) for (c in listOf(false, true)) for (m in listOf(false, true))
                    for ((l, locale) in listOf("ko-KR", "en-US").zip(UserPreferences.Locale.values()))
                        for ((h, hour) in listOf(12, 24).zip(UserPreferences.HourFormat.values())) {
                            val input = valid() + mapOf("theme" to t, "quality" to quality.name, "highContrast" to c,
                                "reducedMotion" to m, "locale" to l, "hourFormat" to h)
                            check(accepted(input) == UserPreferences(theme, quality, c, m, locale, hour)); count++
                        }
            check(count == 384)
        },
        "missing_fields" to { for (key in valid().keys) reject(valid() - key, fields, old) },
        "extra_fields" to { for (key in listOf("effectiveQuality", "approved", "permission", "remoteCommand")) reject(valid() + (key to true), fields, old) },
        "empty" to { reject(emptyMap(), fields) },
        "future_version" to { for (v in listOf(0, -1, 2, Int.MAX_VALUE)) reject(valid() + ("schemaVersion" to v), version, old) },
        "version_types" to { for (v in listOf(1L, 1.0, "1", true, null)) reject(valid() + ("schemaVersion" to v), value, old) },
        "unknown_theme" to { for (v in listOf("Signature", "unknown", "", null, 0)) reject(valid() + ("theme" to v), value, old) },
        "quality" to { for (v in listOf("AOD", "NORMAL", "balanced", "", null, 1)) reject(valid() + ("quality" to v), value, old) },
        "locale" to { for (v in listOf("ko", "en-us", "fr-FR", null, 1)) reject(valid() + ("locale" to v), value, old) },
        "hour" to { for (v in listOf(0, 13, 12L, 24.0, "24", null, true)) reject(valid() + ("hourFormat" to v), value, old) },
        "boolean_types" to { for (key in listOf("highContrast", "reducedMotion")) for (v in listOf(0, "false", null)) reject(valid() + (key to v), value, old) },
        "retain_identity" to { reject(valid() + ("quality" to "AOD"), value, old) },
        "no_baseline" to { reject(valid() + ("schemaVersion" to 2), version) },
        "replace_on_accept" to { val result = PreferenceContract.apply(valid() + ("theme" to "aurora"), old) as PreferenceContract.Result.Accepted; check(result.retained.theme == UserPreferences.Theme.AURORA && old.theme == UserPreferences.Theme.SIGNATURE) },
        "input_mutation" to { val input = valid().toMutableMap(); val result = accepted(input); input["theme"] = "aurora"; check(result.theme == UserPreferences.Theme.SIGNATURE) }
    )
    for ((name, test) in tests) { test(); println("PASS $name") }
    println("PREFERENCE_RESULT ${tests.size} PASS")
}
