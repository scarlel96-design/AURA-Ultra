package io.github.scarlel96.aura.configuration

import java.nio.charset.StandardCharsets.US_ASCII
import java.security.MessageDigest

/** Candidate preset format. A checksum is not proof of authenticity. */
object PresetCodec {
    const val MAX_BYTES = 512
    private const val HEADER = "AURA-PRESET/1"
    private val fields = listOf("schemaVersion", "theme", "quality", "highContrast", "reducedMotion", "locale", "hourFormat")
    enum class Error { SIZE, ENCODING, FORMAT, VERSION, CHECKSUM, PREFERENCES }
    sealed interface Decoded {
        data class Valid(val preferences: UserPreferences) : Decoded
        data class Rejected(val error: Error) : Decoded
    }
    sealed interface Restore {
        data class Rejected(val error: Error) : Restore
        data class Submitted(val decision: PreferenceSync.Decision) : Restore
    }

    private fun wire(p: UserPreferences): Map<String, Any> = mapOf(
        "schemaVersion" to 1,
        "theme" to when (p.theme) {
            UserPreferences.Theme.SIGNATURE -> "signature"
            UserPreferences.Theme.TITANIUM -> "titanium"
            UserPreferences.Theme.CRYSTAL -> "crystal"
            UserPreferences.Theme.ULTRA -> "ultra"
            UserPreferences.Theme.OBSIDIAN -> "obsidian"
            UserPreferences.Theme.CHRONOGRAPH -> "chronograph"
            UserPreferences.Theme.AURORA -> "aurora"
            UserPreferences.Theme.NIGHT_VISION -> "night_vision"
        },
        "quality" to when (p.quality) {
            UserPreferences.Quality.ULTRA -> "ULTRA"
            UserPreferences.Quality.BALANCED -> "BALANCED"
            UserPreferences.Quality.ECO -> "ECO"
        },
        "highContrast" to p.highContrast, "reducedMotion" to p.reducedMotion,
        "locale" to if (p.locale == UserPreferences.Locale.KO_KR) "ko-KR" else "en-US",
        "hourFormat" to if (p.hourFormat == UserPreferences.HourFormat.H12) 12 else 24)

    private fun digest(body: ByteArray): String = MessageDigest.getInstance("SHA-256")
        .digest(body).joinToString("") { "%02x".format(java.util.Locale.ROOT, it.toInt() and 255) }

    fun encode(preferences: UserPreferences): ByteArray {
        val map = wire(preferences)
        val body = HEADER + "\n" + fields.joinToString("\n", postfix = "\n") { "$it=${map.getValue(it)}" }
        return (body + "sha256=" + digest(body.toByteArray(US_ASCII)) + "\n").toByteArray(US_ASCII)
    }

    /** Read stable bytes. Reject noncanonical input and unsupported versions. */
    fun decode(bytes: ByteArray): Decoded {
        fun reject(error: Error) = Decoded.Rejected(error)
        if (bytes.size !in 1..MAX_BYTES) return reject(Error.SIZE)
        val stable = bytes.copyOf()
        if (stable.any { it.toInt() != 10 && it.toInt() !in 32..126 }) return reject(Error.ENCODING)
        val lines = stable.toString(US_ASCII).split('\n')
        if (lines.size != fields.size + 3 || lines.last() != "") return reject(Error.FORMAT)
        if (lines.first() != HEADER) {
            return reject(if (lines.first().startsWith("AURA-PRESET/")) Error.VERSION else Error.FORMAT)
        }
        val checksum = lines[lines.lastIndex - 1]
        if (!checksum.matches(Regex("sha256=[0-9a-f]{64}"))) return reject(Error.FORMAT)
        val body = lines.dropLast(2).joinToString("\n", postfix = "\n")
        if (checksum != "sha256=" + digest(body.toByteArray(US_ASCII))) return reject(Error.CHECKSUM)
        val map = mutableMapOf<String, Any?>()
        for ((index, field) in fields.withIndex()) {
            val line = lines[index + 1]
            if (!line.startsWith("$field=")) return reject(Error.FORMAT)
            val value = line.substring(field.length + 1)
            map[field] = when (field) {
                "schemaVersion" -> if (value == "1") 1 else return reject(Error.VERSION)
                "hourFormat" -> when (value) { "12" -> 12; "24" -> 24; else -> return reject(Error.PREFERENCES) }
                "highContrast", "reducedMotion" -> when (value) { "true" -> true; "false" -> false; else -> return reject(Error.PREFERENCES) }
                else -> value
            }
        }
        return when (val parsed = PreferenceContract.apply(map, null)) {
            is PreferenceContract.Result.Accepted -> Decoded.Valid(parsed.retained)
            is PreferenceContract.Result.Rejected -> reject(Error.PREFERENCES)
        }
    }

    /** Call only after explicit local user confirmation. Never import a revision or session. */
    fun restoreConfirmed(sync: PreferenceSync, baseRevision: Long, bytes: ByteArray): Restore =
        when (val decoded = decode(bytes)) {
            is Decoded.Rejected -> Restore.Rejected(decoded.error)
            is Decoded.Valid -> Restore.Submitted(sync.applyLocal(baseRevision, wire(decoded.preferences)))
        }
}
