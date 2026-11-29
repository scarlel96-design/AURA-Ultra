package io.github.scarlel96.aura.sensors

import kotlin.random.Random

private fun raw(level: Int? = 50, scale: Int? = 100, status: ChargeState = ChargeState.DISCHARGING, plugged: Boolean? = false) = DecodedBattery(level, scale, status, plugged)
private val req = PhoneRequest("peer", "session", "request", 1000L)
private val reply = PhoneReply("peer", "session", "request", 2000L, raw())
private fun phone(r: PhoneReply? = reply, link: PhoneLink = PhoneLink.CONNECTED, now: Long = 2000L, request: PhoneRequest = req) = inspectPhoneReply(request, link, r, now)
private fun no(r: PhoneBatteryResult, why: PhoneReject, link: PhoneLink = PhoneLink.CONNECTED) = check(r == PhoneBatteryResult.NoValue(link, why))
private fun sample(ms: Long, percent: Int, boot: String = "boot", regime: String = "normal", status: ChargeState = ChargeState.DISCHARGING, plugged: Boolean? = false) = DischargeSample(boot, regime, ms, percent, status, plugged)
private val samples = listOf(sample(0, 90), sample(900_000, 85), sample(1_800_000, 80))
private fun estimate(xs: List<DischargeSample> = samples, now: Long = xs.lastOrNull()?.elapsedMs ?: 0L) = estimateDischarge(xs, now)
private fun rejected(r: DischargeResult, why: EstimateReject) = check(r == DischargeResult.NoEstimate(why))

fun main() {
    val tests = listOf<Pair<String, () -> Unit>>(
        "batteryScaleAndZero" to { for ((l,s) in listOf(0 to 100, 1 to 200, 3 to 4, Int.MAX_VALUE to Int.MAX_VALUE)) { val c=inspectBattery(raw(l,s)) as BatteryResult.Candidate; check(c.percent == l.toDouble()*100.0/s) } },
        "batteryMissingAndInvalid" to { check(inspectBattery(raw(null,null)) == BatteryResult.Missing); for (x in listOf(raw(null,100),raw(1,null),raw(-1),raw(101),raw(0,0),raw(0,-1))) check(inspectBattery(x)==BatteryResult.Invalid) },
        "chargeAndPlugIndependent" to { for (s in ChargeState.values()) for(p in listOf(true,false,null)) { val c=inspectBattery(raw(status=s,plugged=p)) as BatteryResult.Candidate; check(c.status==s && c.plugged==p) } },
        "phoneValid" to { val c=phone() as PhoneBatteryResult.Candidate; check(c.battery.percent==50.0 && c.requestStartedMs==1000L && c.receivedMs==2000L) },
        "phoneLinkStates" to { for (l in PhoneLink.values().filter{it!=PhoneLink.CONNECTED}) no(phone(link=l),PhoneReject.LINK,l) },
        "phoneMissingAndBadBattery" to { no(phone(null),PhoneReject.MISSING); no(phone(null,now=31000),PhoneReject.TIMEOUT); no(phone(reply.copy(battery=raw(null,null))),PhoneReject.MISSING); no(phone(reply.copy(battery=raw(101))),PhoneReject.BATTERY) },
        "phonePeerMismatch" to { no(phone(reply.copy(peer="other")),PhoneReject.CORRELATION) },
        "phoneSessionAndRequestMismatch" to { no(phone(reply.copy(session="old")),PhoneReject.CORRELATION); no(phone(reply.copy(request="old")),PhoneReject.CORRELATION) },
        "phoneTokenBounds" to { for(t in listOf("", "a b", "a/1", "x".repeat(129))) no(phone(request=req.copy(request=t)),PhoneReject.TOKEN) },
        "phoneClockOrder" to { no(phone(now=1999),PhoneReject.CLOCK); no(phone(reply.copy(receivedMs=999)),PhoneReject.CLOCK); no(phone(request=req.copy(startedMs=-1)),PhoneReject.CLOCK); no(phone(now=-1),PhoneReject.CLOCK) },
        "phoneTimeoutBoundary" to { check(phone(reply.copy(receivedMs=30999),now=30999) is PhoneBatteryResult.Candidate); no(phone(reply.copy(receivedMs=31000),now=31000),PhoneReject.TIMEOUT) },
        "phoneStaleFromRequest" to { check(phone(now=300999) is PhoneBatteryResult.Candidate); no(phone(now=301000),PhoneReject.STALE); no(phone(now=Long.MAX_VALUE),PhoneReject.STALE) },
        "phoneExtremeMonotonic" to { val r=req.copy(startedMs=Long.MAX_VALUE-2); check(phone(reply.copy(receivedMs=Long.MAX_VALUE-1),now=Long.MAX_VALUE,request=r) is PhoneBatteryResult.Candidate) },
        "estimateLinear" to { val c=estimate() as DischargeResult.LinearEstimate; check(c.minutes==240L && c.asOfMs==1800000L && c.sampleSpanMs==1800000L && c.dropPoints==10) },
        "estimateCount" to { rejected(estimate(emptyList()),EstimateReject.COUNT); rejected(estimate(samples.take(2)),EstimateReject.COUNT); rejected(estimate(List(129){samples[0]}),EstimateReject.COUNT) },
        "estimateChargeRejected" to { for (s in ChargeState.values().filter{it!=ChargeState.DISCHARGING}) rejected(estimate(samples.toMutableList().apply{this[1]=this[1].copy(status=s)}),EstimateReject.CHARGE); for(p in listOf(true,null)) rejected(estimate(samples.toMutableList().apply{this[1]=this[1].copy(plugged=p)}),EstimateReject.CHARGE) },
        "estimateIdentity" to { rejected(estimate(samples.toMutableList().apply{this[1]=this[1].copy(boot="other")}),EstimateReject.IDENTITY); rejected(estimate(samples.toMutableList().apply{this[1]=this[1].copy(regime="eco")}),EstimateReject.IDENTITY) },
        "estimateTimeAndGap" to { rejected(estimate(samples.toMutableList().apply{this[1]=this[1].copy(elapsedMs=0)}),EstimateReject.TIME); rejected(estimate(samples,1799999),EstimateReject.TIME); rejected(estimate(listOf(sample(0,90),sample(7200001,85),sample(8000000,80))),EstimateReject.GAP) },
        "estimateFreshness" to { check(estimate(samples,2099999) is DischargeResult.LinearEstimate); rejected(estimate(samples,2100000),EstimateReject.STALE) },
        "estimateRangeAndRise" to { rejected(estimate(samples.toMutableList().apply{this[1]=this[1].copy(percent=101)}),EstimateReject.RANGE); rejected(estimate(listOf(sample(0,90),sample(900000,91),sample(1800000,80))),EstimateReject.RISING) },
        "estimateSpanAndDrop" to { rejected(estimate(listOf(sample(0,90),sample(900000,85),sample(1799999,80))),EstimateReject.SPAN); rejected(estimate(listOf(sample(0,90),sample(900000,90),sample(1800000,88))),EstimateReject.DROP); rejected(estimate(List(5){sample(it*7200000L,90-it*3)}),EstimateReject.SPAN) },
        "estimateHorizonAndZero" to { rejected(estimate(listOf(sample(0,100),sample(7200000,99),sample(14400000,97))),EstimateReject.HORIZON); val c=estimate(listOf(sample(0,10),sample(900000,5),sample(1800000,0))) as DischargeResult.LinearEstimate; check(c.minutes==0L) },
        "estimateRandomOracle" to { val rng=Random(20261129); repeat(10000){ val a=rng.nextInt(3,101); val b=rng.nextInt(0,a-2); val span=rng.nextLong(1800000,14400001); val xs=listOf(sample(0,a),sample(span/2,(a+b)/2),sample(span,b)); val actual=estimate(xs); val n=b.toLong()*span; val drop=a-b; if(n>259200000L*drop) rejected(actual,EstimateReject.HORIZON) else check((actual as DischargeResult.LinearEstimate).minutes==java.math.BigInteger.valueOf(n).divide(java.math.BigInteger.valueOf(drop*60000L)).toLong()) } },
    )
    for ((name,test) in tests) { try { test(); println("PASS $name") } catch(e:Throwable) { throw IllegalStateException("FAIL $name",e) } }
    println("BATTERY_INPUT_RESULT ${tests.size} PASS / 0 FAIL; random estimates 10000")
}
