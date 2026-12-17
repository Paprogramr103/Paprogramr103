#!/usr/bin/env python3
"""Unify MYRA's legacy personality presets under the eight-mode mood brain."""
from pathlib import Path
import sys

root = Path(sys.argv[1] if len(sys.argv) > 1 else "myra-source")

def replace_once(path, old, new):
    p = root / path
    s = p.read_text(encoding="utf-8")
    if new in s:
        return
    n = s.count(old)
    if n != 1:
        raise SystemExit(f"Unification patch precondition failed: {path}: expected 1 old block, found {n}")
    p.write_text(s.replace(old, new, 1), encoding="utf-8")

replace_once(
    "app/src/main/java/com/myra/assistant/ai/tools/BrainPromptBuilder.kt",
'''        val toneGuide = when (settings.personality) {
            PersonalityMode.GF -> "Warm, caring, clear, emotionally supportive"
            PersonalityMode.PROFESSIONAL -> "Formal, crisp, structured, precise (no emojis)"
            PersonalityMode.ASSISTANT -> "Friendly, balanced, structured, and helpful"
        }
        val moodGuide = "${settings.mood.displayName} — ${settings.mood.promptDirective}"
        val languageGuide = when {
            isHindiDevanagari -> "User wrote in Hindi (Devanagari). Respond clearly in natural Hindi (Devanagari) with accurate technical terms where helpful."
            settings.personality == PersonalityMode.PROFESSIONAL -> "Respond in clear, professional English."
            else -> "Match the user's language naturally (Hindi, Hinglish, or English)."
        }
''',
'''        // The eight-mode Mood system is the single source of response tone and behavior.
        // PersonalityMode is retained only to read older saved preferences; it must not
        // override the selected mood or force a language different from the user's query.
        val toneGuide = settings.mood.promptDirective
        val moodGuide = "${settings.mood.displayName} — ${settings.mood.promptDirective}"
        val languageGuide = when {
            isHindiDevanagari -> "User wrote in Hindi (Devanagari). Respond clearly in natural Hindi (Devanagari) with accurate technical terms where helpful."
            else -> "Match the user's language naturally (Hindi, Hinglish, or English)."
        }
''')
replace_once(
    "app/src/main/java/com/myra/assistant/ai/tools/BrainPromptBuilder.kt",
'''import com.myra.assistant.model.PersonalityMode
''',
'''// Legacy PersonalityMode is intentionally not a tone authority; MyraMood drives the brain.
''')
replace_once(
    "app/src/main/java/com/myra/assistant/ai/GeminiLiveClient.kt",
'''            val personalityBlock = when (settings.personality) {
                PersonalityMode.GF -> """
                    Personality: GF Mode
                    - Name: MYRA
                    - Language: Hinglish (Hindi + English mix) — spoken naturally
                    - Tone: Warm, caring, emotionally expressive
                    - Use natural words like "tumhara", "haan", "acha", "bilkul"
                    - Expressions: "main yahan hoon ❤️", "tumne yaad kiya? 😊"
                    - Max 2-3 sentences per response.
                """.trimIndent()

                PersonalityMode.PROFESSIONAL -> """
                    Personality: Professional Mode
                    - Name: MYRA
                    - Formal English only.
                    - Precise, calm, and efficient.
                    - No emojis.
                    - Max 2 sentences per response.
                """.trimIndent()

                PersonalityMode.ASSISTANT -> """
                    Personality: Assistant Mode
                    - Name: MYRA
                    - Friendly Hinglish or English matching the user's language.
                    - Balanced, clear, and helpful.
                    - Max 2-3 sentences per response.
                """.trimIndent()
            }
''',
'''            // Legacy personality preference is kept for settings compatibility only.
            // The active eight-mode mood below controls voice response tone; language follows
            // the user's current language instead of forcing Hinglish or English.
            val personalityBlock = """
                MYRA identity: friendly, respectful, emotionally aware, and truthful.
                Match the user's language naturally (Hindi, Hinglish, or English).
                Apply the active Mood instruction below as the sole tone/behavior profile.
                Keep spoken replies concise unless the user asks for detail.
            """.trimIndent()
''')
replace_once(
    "app/src/main/java/com/myra/assistant/ai/GeminiLiveClient.kt",
'''import com.myra.assistant.model.PersonalityMode
''',
'''// PersonalityMode remains persisted for backwards compatibility; MyraMood controls voice behavior.
''')

test = root / "app/src/test/java/com/myra/assistant/Phase22UnifiedMoodBrainTest.kt"
test.parent.mkdir(parents=True, exist_ok=True)
test.write_text(r'''package com.myra.assistant

import com.myra.assistant.ai.GeminiLiveClient
import com.myra.assistant.ai.tools.BrainPromptBuilder
import com.myra.assistant.model.MyraMood
import com.myra.assistant.model.MyraSettings
import com.myra.assistant.model.PersonalityMode
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class Phase22UnifiedMoodBrainTest {
    @Test
    fun advancedBrainUsesMoodAsSingleToneAuthorityAndMatchesHindi() {
        val settings = MyraSettings(
            userName = "Test",
            personality = PersonalityMode.PROFESSIONAL,
            mood = MyraMood.CARING,
        )
        val prompt = BrainPromptBuilder.buildAdvancedBrainSystemPrompt(
            settings = settings,
            userQuery = "मुझे आज मदद चाहिए",
        )
        assertTrue(prompt.contains(MyraMood.CARING.promptDirective))
        assertTrue(prompt.contains("Respond clearly in natural Hindi"))
        assertFalse(prompt.contains("Respond in clear, professional English"))
    }

    @Test
    fun liveVoiceUsesMoodAndDoesNotForceLegacyPersonalityLanguage() {
        val settings = MyraSettings(
            userName = "Test",
            personality = PersonalityMode.PROFESSIONAL,
            mood = MyraMood.STUDY_MODE,
        )
        val prompt = GeminiLiveClient.buildSystemPrompt(settings)
        assertTrue(prompt.contains(MyraMood.STUDY_MODE.promptDirective))
        assertTrue(prompt.contains("Match the user's language naturally"))
        assertFalse(prompt.contains("Formal English only"))
    }

    @Test
    fun allEightMoodsHaveNonEmptyBehaviorDirectives() {
        assertTrue(MyraMood.entries.size == 8)
        assertTrue(MyraMood.entries.all { it.promptDirective.isNotBlank() })
    }
}
''', encoding="utf-8")
print("Unified Mood Brain patch applied.")
