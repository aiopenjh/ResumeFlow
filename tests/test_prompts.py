import unittest

from review.prompts import render_hr_review_prompt, render_tech_review_prompt


SAMPLE_RESUME = """\
[2쪽] 주문 API를 설계하고 중복 주문을 막기 위해 멱등 키를 도입했다.
[2쪽] 희망 연봉 5500만 원.
"""


class PromptTests(unittest.TestCase):
    def test_roles_render_the_same_resume_with_distinct_review_criteria(self):
        tech = render_tech_review_prompt(
            target_role="백엔드 개발자",
            role_criteria="API 설계와 중복 요청 처리 경험",
            resume_text=SAMPLE_RESUME,
        )
        hr = render_hr_review_prompt(
            target_role="백엔드 개발자",
            hr_criteria="주 2회 사무실 근무 가능 여부",
            resume_text=SAMPLE_RESUME,
        )

        self.assertIn("역할: 실무 리드", tech)
        self.assertIn("지원 직무: 백엔드 개발자", tech)
        self.assertIn("승인된 평가 기준:\nAPI 설계와 중복 요청 처리 경험", tech)
        self.assertIn("역할: HR 담당관", hr)
        self.assertIn("지원 직무: 백엔드 개발자", hr)
        self.assertIn("승인된 HR 평가 기준:\n주 2회 사무실 근무 가능 여부", hr)
        self.assertNotIn("API 설계와 중복 요청 처리 경험", hr)
        self.assertIn("[2쪽] 희망 연봉 5500만 원.", hr)
        self.assertIn("희망 연봉은 이력서에 명시된 경우에만 원문 표현과 페이지를 기록한다.", hr)
        self.assertIn("회사 연봉 밴드 부합 여부는 별도 도구에서 판정한다.", hr)
        self.assertIn("합격·불합격 판정을 내리지 않는다.", hr)
        self.assertNotIn("승인된 연봉 상한", tech)

        for role, prompt in (("tech", tech), ("hr", hr)):
            with self.subTest(role=role):
                self.assertIn(SAMPLE_RESUME, prompt)
                self.assertIn("원문 페이지 번호", prompt)
                self.assertIn("'확인 필요'", prompt)
                self.assertIn("추측하지 않는다", prompt)
                self.assertIn(
                    "생년월일·연락처 등 직무와 무관한 정보는 평가에 사용하거나 응답에 포함하지 않는다",
                    prompt,
                )

    def test_copier_service_uses_only_its_approved_criteria(self):
        resume = "[1쪽] 용지 급지 불량의 원인을 찾아 롤러를 교체했다."
        prompt = render_tech_review_prompt(
            target_role="복합기 AS 기사",
            role_criteria="급지 불량 진단과 소모품·부품 교체 경험",
            resume_text=resume,
        )

        self.assertIn("지원 직무: 복합기 AS 기사", prompt)
        self.assertIn("승인된 평가 기준:\n급지 불량 진단과 소모품·부품 교체 경험", prompt)
        self.assertIn("새로운 평가 기준을 만들지 않는다", prompt)
        self.assertIn(resume, prompt)
        self.assertNotIn("API", prompt)

    def test_missing_role_or_criteria_returns_only_confirmation_message(self):
        for role, criteria in (
            ("", "장애 진단"),
            ("복합기 AS 기사", ""),
            ("  ", "장애 진단"),
            ("복합기 AS 기사", "\n\t"),
        ):
            with self.subTest(role=role, criteria=criteria):
                result = render_tech_review_prompt(
                    target_role=role, role_criteria=criteria, resume_text=SAMPLE_RESUME
                )
                self.assertEqual(result, "평가 기준 확인 필요")

    def test_hr_copier_service_uses_its_criteria_and_flags_missing_salary(self):
        resume = "[1쪽] 고객사 현장 방문 근무 경험 2년."
        prompt = render_hr_review_prompt(
            target_role="복합기 AS 기사",
            hr_criteria="고객사 현장 방문 근무 가능 여부",
            resume_text=resume,
        )

        self.assertIn("지원 직무: 복합기 AS 기사", prompt)
        self.assertIn("승인된 HR 평가 기준:\n고객사 현장 방문 근무 가능 여부", prompt)
        self.assertNotIn("주 2회 사무실 근무", prompt)
        self.assertIn("승인된 HR 기준을 이력서 근거와 대조한다.", prompt)
        self.assertIn("근거 또는 페이지를 확인할 수 없으면 해당 항목에 '확인 필요'", prompt)
        self.assertIn("희망 연봉이 명시되지 않으면 해당 항목에 '확인 필요'", prompt)
        self.assertIn(resume, prompt)
        self.assertNotIn("5500만 원", prompt)

    def test_hr_requires_role_and_approved_criteria(self):
        for role, criteria in (
            ("", "현장 방문 근무 가능 여부"),
            ("복합기 AS 기사", ""),
            ("\t", "현장 방문 근무 가능 여부"),
            ("복합기 AS 기사", " \n"),
        ):
            with self.subTest(role=role, criteria=criteria):
                result = render_hr_review_prompt(
                    target_role=role, hr_criteria=criteria, resume_text=SAMPLE_RESUME
                )
                self.assertEqual(result, "평가 기준 확인 필요")
