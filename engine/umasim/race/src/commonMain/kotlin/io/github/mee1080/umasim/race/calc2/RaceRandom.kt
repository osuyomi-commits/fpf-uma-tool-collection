/*
 * This file is part of a derivative of umasim (https://github.com/mee1080/umasim).
 * Added by osuyomi-commits on 2026-12-11 (not part of the original umasim).
 *
 * umasim is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as published by
 * the Free Software Foundation, either version 3 of the License, or
 * (at your option) any later version.
 *
 * umasim is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU Affero General Public License for more details.
 *
 * You should have received a copy of the GNU Affero General Public License
 * along with umasim.  If not, see <https://www.gnu.org/licenses/>.
 */
// 【派生版で追加】レース計算の乱数の出どころ。
package io.github.mee1080.umasim.race.calc2

import kotlin.random.Random

/**
 * レース計算で使う乱数の出どころ。
 *
 * - 共有モード（[shared]、既定）: どの用途でも同じ1本の [Random] を返す。
 *   呼ぶ順番は upstream と同じなので、`Random.Default` を渡せば upstream と全く同じ動きになる。
 * - 分割モード（[split]、測定用の opt-in。RaceSetting の activationRate か splitRandom で選ぶ）: 用途ごと（スキルごと・環境の判定ごと）に別の [Random] を返す。
 *   あるスキルを足しても、ほかの用途の乱数の並びがずれないので、対照とスキルありのペア比較で共通の乱数が保てる。
 */
class RaceRandom private constructor(
    // 共有モードで返す乱数（分割モードでは使わない）
    private val base: Random,
    // 分割モードの種（null なら共有モード）
    private val splitSeed: Long?,
) {

    companion object {
        /** upstream と同じ既定の動き（グローバルな Random.Default を共有） */
        val DEFAULT = RaceRandom(Random.Default, null)

        /** 1本の乱数をすべての用途で共有する（呼ぶ順番は upstream と同じ） */
        fun shared(random: Random): RaceRandom = if (random === Random.Default) DEFAULT else RaceRandom(random, null)

        /** 用途ごとに別の乱数を使う（測定用） */
        fun split(seed: Long): RaceRandom = RaceRandom(Random.Default, seed)

        /** 種と文字列から別の種を作る（splitmix64 で混ぜる。String.hashCode は全プラットフォームで同じ式） */
        fun mixSeed(seed: Long, key: String): Long = mixSeed(seed, key.hashCode().toLong())

        /** 種と整数から別の種を作る（splitmix64） */
        fun mixSeed(seed: Long, value: Long): Long {
            var z = seed + (value + 1) * -7046029254386353131L // 0x9E3779B97F4A7C15
            z = (z xor (z ushr 30)) * -4658895280553007687L // 0xBF58476D1CE4E5B9
            z = (z xor (z ushr 27)) * -7723592293110705685L // 0x94D049BB133111EB
            return z xor (z ushr 31)
        }
    }

    // 分割モードで作った用途ごとの乱数
    private val streams = HashMap<String, Random>()

    /** 分割モードかどうか */
    val isSplit: Boolean get() = splitSeed != null

    /** 共有モードで Random.Default を使っているか（upstream の shuffled() をそのまま呼ぶかの判定に使う） */
    val usesPlatformDefault: Boolean get() = splitSeed == null && base === Random.Default

    /** 用途 [purpose] の乱数。共有モードではいつも同じ1本を返す */
    fun of(purpose: String): Random {
        val seed = splitSeed ?: return base
        return streams.getOrPut(purpose) { Random(mixSeed(seed, purpose)) }
    }

    /** スキル [skillId] 用の乱数 */
    fun ofSkill(skillId: String): Random = of("skill:$skillId")

    /** 仮想ペースメーカーなど、別の走者用の乱数。共有モードでは同じものを返す（upstream と同じ） */
    fun child(name: String): RaceRandom {
        val seed = splitSeed ?: return this
        return RaceRandom(base, mixSeed(seed, "child:$name"))
    }

    /**
     * リストを混ぜる。Random.Default の共有モードでは upstream と同じ shuffled()（JVM では java.util.Collections.shuffle）を呼び、
     * それ以外では渡した乱数で混ぜる（種を固定したときに結果がそろうようにするため）
     */
    fun <T> shuffled(list: List<T>, purpose: String): List<T> {
        return if (usesPlatformDefault) list.shuffled() else list.shuffled(of(purpose))
    }

    /** ランダムに1つ選ぶ（upstream の randomOrNull() は Random.Default を使う） */
    fun <T> randomOrNull(list: List<T>, purpose: String): T? {
        return list.randomOrNull(of(purpose))
    }
}
