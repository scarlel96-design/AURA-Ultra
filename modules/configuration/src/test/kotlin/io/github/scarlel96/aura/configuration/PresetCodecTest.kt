package io.github.scarlel96.aura.configuration

import java.nio.charset.StandardCharsets.US_ASCII
import java.security.MessageDigest
import io.github.scarlel96.aura.configuration.UserPreferences.*
import io.github.scarlel96.aura.configuration.PresetCodec.Error

private fun sample() = UserPreferences(Theme.SIGNATURE, Quality.BALANCED, true, false, Locale.KO_KR, HourFormat.H24)
private fun encoded(p: UserPreferences = sample()) = PresetCodec.encode(p)
private fun body() = encoded().toString(US_ASCII).substringBefore("sha256=")
private fun seal(body: String): ByteArray {
    val hash = MessageDigest.getInstance("SHA-256").digest(body.toByteArray(US_ASCII))
        .joinToString("") { (it.toInt() and 255).toString(16).padStart(2, '0') }
    return (body + "sha256=" + hash + "\n").toByteArray(US_ASCII)
}
private fun reject(bytes: ByteArray, error: Error) {
    check(PresetCodec.decode(bytes) == PresetCodec.Decoded.Rejected(error)) { "Expected $error" }
}
private fun submit(s: PreferenceSync, rev: Long, bytes: ByteArray = encoded()) =
    (PresetCodec.restoreConfirmed(s, rev, bytes) as PresetCodec.Restore.Submitted).decision
fun main() {
    val tests = linkedMapOf<String, () -> Unit>(
        "golden" to { check(body() == "AURA-PRESET/1\nschemaVersion=1\ntheme=signature\nquality=BALANCED\nhighContrast=true\nreducedMotion=false\nlocale=ko-KR\nhourFormat=24\n"); check(encoded().contentEquals(seal(body()))) },
        "matrix" to { var n = 0; for(t in Theme.values()) for(q in Quality.values()) for(c in listOf(false,true)) for(m in listOf(false,true)) for(l in Locale.values()) for(h in HourFormat.values()) { val p = UserPreferences(t,q,c,m,l,h); val b = encoded(p); check(PresetCodec.decode(b) == PresetCodec.Decoded.Valid(p)); check(b.contentEquals(encoded(p))); n++ }; check(n == 384) },
        "deterministic" to { val a = encoded(); a[0] = 0; check(encoded().contentEquals(seal(body()))) },
        "size" to { reject(byteArrayOf(),Error.SIZE); reject(ByteArray(PresetCodec.MAX_BYTES+1),Error.SIZE) },
        "encoding" to { for(v in listOf(0,13,127,128,255)) { val b = encoded(); b[2]=v.toByte(); reject(b,Error.ENCODING) } },
        "truncation" to { val b = encoded(); for(n in 1 until b.size) check(PresetCodec.decode(b.copyOf(n)) is PresetCodec.Decoded.Rejected) },
        "checksum" to { val b = encoded(); val i = b.toString(US_ASCII).indexOf("signature"); b[i]='S'.code.toByte(); reject(b,Error.CHECKSUM) },
        "bit_flips" to { val b = encoded(); for(i in b.indices) for(bit in 0..7) { val c = b.copyOf(); c[i]=(c[i].toInt() xor (1 shl bit)).toByte(); check(PresetCodec.decode(c) is PresetCodec.Decoded.Rejected) } },
        "header" to { reject(seal(body().replace("AURA-PRESET/1","OTHER/1")),Error.FORMAT) },
        "format_version" to { reject(seal(body().replace("AURA-PRESET/1","AURA-PRESET/2")),Error.VERSION) },
        "schema_version" to { reject(seal(body().replace("schemaVersion=1","schemaVersion=2")),Error.VERSION) },
        "duplicate" to { reject(seal(body().replace("quality=BALANCED","theme=aurora")),Error.FORMAT) },
        "extra" to { reject(seal(body()+"permission=true\n"),Error.FORMAT) },
        "missing" to { reject(seal(body().replace("locale=ko-KR\n","")),Error.FORMAT) },
        "reordered" to { reject(seal(body().replace("theme=signature\nquality=BALANCED","quality=BALANCED\ntheme=signature")),Error.FORMAT) },
        "invalid_values" to { for((a,b) in listOf("theme=signature" to "theme=UNKNOWN","quality=BALANCED" to "quality=AOD","highContrast=true" to "highContrast=TRUE","reducedMotion=false" to "reducedMotion=0","locale=ko-KR" to "locale=fr-FR","hourFormat=24" to "hourFormat=024")) reject(seal(body().replace(a,b)),Error.PREFERENCES) },
        "checksum_shape" to { reject((body()+"sha256="+"A".repeat(64)+"\n").toByteArray(US_ASCII),Error.FORMAT) },
        "trailing" to { reject(encoded()+byteArrayOf(10),Error.FORMAT) },
        "restore" to { val s=PreferenceSync(); val d=submit(s,0); check(d.outcome==PreferenceSync.Outcome.APPLIED && d.retained.revision==1L && d.retained.preferences==sample()) },
        "restore_noop" to { val s=PreferenceSync(); submit(s,0); val p=s.snapshot(); check(submit(s,1).outcome==PreferenceSync.Outcome.UNCHANGED && s.snapshot()===p) },
        "restore_stale" to { val s=PreferenceSync(); submit(s,0); val p=s.snapshot(); check(submit(s,0,encoded(sample().copy(theme=Theme.AURORA))).outcome==PreferenceSync.Outcome.STALE && s.snapshot()===p) },
        "restore_ahead" to { val s=PreferenceSync(); val p=s.snapshot(); check(submit(s,1).outcome==PreferenceSync.Outcome.AHEAD && s.snapshot()===p) },
        "restore_invalid" to { val s=PreferenceSync(); submit(s,0); val p=s.snapshot(); val b=encoded(); b[5]=0; check(PresetCodec.restoreConfirmed(s,1,b)==PresetCodec.Restore.Rejected(Error.ENCODING) && s.snapshot()===p) },
        "restore_ceiling" to { val s=PreferenceSync(PreferenceSync.Snapshot(Long.MAX_VALUE,sample())); val p=s.snapshot(); check(submit(s,Long.MAX_VALUE,encoded(sample().copy(theme=Theme.AURORA))).outcome==PreferenceSync.Outcome.EXHAUSTED && s.snapshot()===p) },
        "no_authority" to { val s=PreferenceSync(); val p=s.snapshot(); val b=seal(body().replace("quality=BALANCED","approved=true")); check(PresetCodec.restoreConfirmed(s,0,b)==PresetCodec.Restore.Rejected(Error.FORMAT) && s.snapshot()===p) }
    )
    for((name,test) in tests) { test(); println("PASS $name") }
    println("PRESET_RESULT ${tests.size} PASS")
}
