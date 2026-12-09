COMMON_REVIEW_RULES = """\
이력서에서 확인한 근거마다 원문 페이지 번호를 적는다.
근거 또는 페이지를 확인할 수 없으면 해당 항목에 '확인 필요'라고 표시한다.
이력서에 없는 사실은 추측하지 않는다.
생년월일·연락처 등 직무와 무관한 정보는 평가에 사용하거나 응답에 포함하지 않는다.
"""

REVIEW_CRITERIA_REQUIRED = "평가 기준 확인 필요"

TECH_REVIEW_INSTRUCTIONS = """\
역할: 실무 리드
지원 직무: {target_role}

승인된 평가 기준:
{role_criteria}

승인된 기준에 해당하는 이력서 근거만 검토한다. 새로운 평가 기준을 만들지 않는다.
{common_rules}
"""

HR_REVIEW_INSTRUCTIONS = """\
역할: HR 담당관
지원 직무: {target_role}

승인된 HR 평가 기준:
{hr_criteria}

승인된 HR 기준을 이력서 근거와 대조한다. 새로운 평가 기준을 만들지 않는다.
희망 연봉은 이력서에 명시된 경우에만 원문 표현과 페이지를 기록한다.
희망 연봉이 명시되지 않으면 해당 항목에 '확인 필요'라고 표시한다.
회사 연봉 밴드 부합 여부는 별도 도구에서 판정한다. 합격·불합격 판정을 내리지 않는다.
{common_rules}
"""

RESUME_MESSAGE = """\
이력서 원문:
{resume_text}
"""


def render_tech_review_prompt(*, target_role: str, role_criteria: str, resume_text: str) -> str:
    """직무나 승인 기준이 비면 평가를 중단하고 확인 문구만 반환한다."""
    target_role = target_role.strip()
    role_criteria = role_criteria.strip()
    if not target_role or not role_criteria:
        return REVIEW_CRITERIA_REQUIRED

    instructions = TECH_REVIEW_INSTRUCTIONS.format(
        target_role=target_role,
        role_criteria=role_criteria,
        common_rules=COMMON_REVIEW_RULES,
    )
    resume_message = RESUME_MESSAGE.format(resume_text=resume_text)
    return "{instructions}{resume_message}".format(
        instructions=instructions, resume_message=resume_message
    )


def render_hr_review_prompt(*, target_role: str, hr_criteria: str, resume_text: str) -> str:
    """직무나 승인된 HR 기준이 비면 확인 문구만 반환한다."""
    target_role = target_role.strip()
    hr_criteria = hr_criteria.strip()
    if not target_role or not hr_criteria:
        return REVIEW_CRITERIA_REQUIRED

    instructions = HR_REVIEW_INSTRUCTIONS.format(
        target_role=target_role,
        hr_criteria=hr_criteria,
        common_rules=COMMON_REVIEW_RULES,
    )
    resume_message = RESUME_MESSAGE.format(resume_text=resume_text)
    return "{instructions}{resume_message}".format(
        instructions=instructions, resume_message=resume_message
    )
