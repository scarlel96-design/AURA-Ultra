package io.github.scarlel96.aura.configuration

/** Requested preferences only. Never grants runtime authority or theme approval. */
data class UserPreferences(
    val theme: Theme,
    val quality: Quality,
    val highContrast: Boolean,
    val reducedMotion: Boolean,
    val locale: Locale,
    val hourFormat: HourFormat
) {
    enum class Theme { SIGNATURE, TITANIUM, CRYSTAL, ULTRA, OBSIDIAN, CHRONOGRAPH, AURORA, NIGHT_VISION }
    enum class Quality { ULTRA, BALANCED, ECO }
    enum class Locale { KO_KR, EN_US }
    enum class HourFormat { H12, H24 }
}

object PreferenceContract {
    private val keys = setOf("schemaVersion", "theme", "quality", "highContrast",
        "reducedMotion", "locale", "hourFormat")

    enum class Rejection { INVALID_FIELDS, UNSUPPORTED_VERSION, INVALID_VALUE }

    sealed interface Result {
        val retained: UserPreferences?
        data class Accepted(override val retained: UserPreferences) : Result
        data class Rejected(val reason: Rejection, override val retained: UserPreferences?) : Result
    }

    /** Read a decoded, stable input map. The transport must reject duplicate keys. */
    fun apply(input: Map<String, Any?>, previous: UserPreferences?): Result {
        if (input.keys != keys) return Result.Rejected(Rejection.INVALID_FIELDS, previous)
        val version = input["schemaVersion"]
        if (version !is Int) return Result.Rejected(Rejection.INVALID_VALUE, previous)
        if (version != 1) return Result.Rejected(Rejection.UNSUPPORTED_VERSION, previous)
        val theme = when (input["theme"] as? String) {
            "signature" -> UserPreferences.Theme.SIGNATURE
            "titanium" -> UserPreferences.Theme.TITANIUM
            "crystal" -> UserPreferences.Theme.CRYSTAL
            "ultra" -> UserPreferences.Theme.ULTRA
            "obsidian" -> UserPreferences.Theme.OBSIDIAN
            "chronograph" -> UserPreferences.Theme.CHRONOGRAPH
            "aurora" -> UserPreferences.Theme.AURORA
            "night_vision" -> UserPreferences.Theme.NIGHT_VISION
            else -> null
        }
        val quality = when (input["quality"] as? String) {
            "ULTRA" -> UserPreferences.Quality.ULTRA
            "BALANCED" -> UserPreferences.Quality.BALANCED
            "ECO" -> UserPreferences.Quality.ECO
            else -> null
        }
        val locale = when (input["locale"] as? String) {
            "ko-KR" -> UserPreferences.Locale.KO_KR
            "en-US" -> UserPreferences.Locale.EN_US
            else -> null
        }
        val hour = when (input["hourFormat"] as? Int) {
            12 -> UserPreferences.HourFormat.H12
            24 -> UserPreferences.HourFormat.H24
            else -> null
        }
        val contrast = input["highContrast"] as? Boolean
        val motion = input["reducedMotion"] as? Boolean
        if (theme == null || quality == null || locale == null || hour == null ||
            contrast == null || motion == null) return Result.Rejected(Rejection.INVALID_VALUE, previous)
        return Result.Accepted(UserPreferences(theme, quality, contrast, motion, locale, hour))
    }
}
