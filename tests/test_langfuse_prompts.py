import unittest

from integrations.langfuse import (
    CHAIR_PROMPT_NAME,
    HR_PROMPT_NAME,
    REGISTRATION_MESSAGES,
    TECH_PROMPT_NAME,
    load_staging_prompt,
)


class FakeChatPrompt:
    version = 3

    def __init__(self, messages):
        self.messages = messages

    def get_langchain_prompt(self):
        messages = []
        for message in self.messages:
            content = message["content"].replace("{{", "{").replace("}}", "}")
            messages.append({"role": message["role"], "content": content})
        return messages


class FakeLangfuse:
    def __init__(self):
        self.calls = []

    def get_prompt(self, *, name, label, type, cache_ttl_seconds):
        self.calls.append((name, label, type, cache_ttl_seconds))
        return FakeChatPrompt(REGISTRATION_MESSAGES[name])


class LangfusePromptTests(unittest.TestCase):
    def test_staging_chat_prompts_for_each_role(self):
        langfuse = FakeLangfuse()
        target_role = "복합기 AS 기사"
        tech_criteria = "급지 불량 진단"
        hr_criteria = "고객사 현장 방문 근무"
        resume_text = "[1쪽] 급지 롤러를 교체했다."
        review_notes = "실무: 급지 불량 진단 확인. HR: 현장 방문 근거 확인 필요."

        cases = (
            (
                CHAIR_PROMPT_NAME, "채용 위원장",
                {"target_role": target_role, "role_criteria": tech_criteria,
                 "hr_criteria": hr_criteria, "review_notes": review_notes},
                [tech_criteria, hr_criteria], review_notes,
            ),
            (
                TECH_PROMPT_NAME, "실무 리드",
                {"target_role": target_role, "role_criteria": tech_criteria, "resume_text": resume_text},
                [tech_criteria], resume_text,
            ),
            (
                HR_PROMPT_NAME, "HR 담당관",
                {"target_role": target_role, "hr_criteria": hr_criteria, "resume_text": resume_text},
                [hr_criteria], resume_text,
            ),
        )
        for name, role, values, criteria, user_text in cases:
            with self.subTest(name=name):
                self.assertIn("{{target_role}}", REGISTRATION_MESSAGES[name][0]["content"])
                prompt = load_staging_prompt(langfuse, name)
                system, user = prompt.format_messages(**values)

                self.assertEqual(langfuse.calls[-1], (name, "staging", "chat", 0))
                self.assertEqual(prompt.metadata["langfuse_prompt"].version, 3)
                self.assertEqual(system.type, "system")
                self.assertEqual(user.type, "human")
                self.assertIn(role, system.content)
                self.assertIn(target_role, system.content)
                self.assertIn("원문 페이지 번호", system.content)
                for criterion in criteria:
                    self.assertIn(criterion, system.content)
                self.assertNotIn(user_text, system.content)
                self.assertIn(user_text, user.content)
