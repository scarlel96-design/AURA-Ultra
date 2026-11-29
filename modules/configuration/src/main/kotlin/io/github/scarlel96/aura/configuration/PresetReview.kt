package io.github.scarlel96.aura.configuration

/** One local review at a time. The UI owns the trusted confirmation gesture. */
class PresetReview(private val sync: PreferenceSync) {
    class Review internal constructor(val baseline: PreferenceSync.Snapshot, val proposed: UserPreferences)
    sealed interface Preparation {
        data class Ready(val review: Review) : Preparation
        data class Rejected(val error: PresetCodec.Error) : Preparation
    }
    sealed interface Confirmation {
        data object NotPending : Confirmation
        data class Completed(val result: PresetCodec.Restore) : Confirmation
    }

    private var pending: Review? = null

    /** Replace any previous review, including on invalid input. Read stable input bytes. */
    @Synchronized fun prepare(bytes: ByteArray): Preparation {
        pending = null
        return when (val decoded = PresetCodec.decode(bytes)) {
            is PresetCodec.Decoded.Rejected -> Preparation.Rejected(decoded.error)
            is PresetCodec.Decoded.Valid -> {
                val review = Review(sync.snapshot(), decoded.preferences)
                pending = review
                Preparation.Ready(review)
            }
        }
    }

    @Synchronized fun cancel(review: Review): Boolean {
        if (pending !== review) return false
        pending = null
        return true
    }

    /** Clear pending confirmation when the UI is closed or recreated. */
    @Synchronized fun clear() { pending = null }

    /** Consume the exact review once. Do not reread the original file or refresh its revision. */
    @Synchronized fun confirm(review: Review): Confirmation {
        if (pending !== review) return Confirmation.NotPending
        pending = null
        return Confirmation.Completed(PresetCodec.restoreConfirmed(sync, review.baseline.revision,
            PresetCodec.encode(review.proposed)))
    }
}
