from langchain_core.prompts import ChatPromptTemplate

from review.prompts import (
    COMMON_REVIEW_RULES,
    HR_REVIEW_INSTRUCTIONS,
    RESUME_MESSAGE,
    TECH_REVIEW_INSTRUCTIONS,
)


TARGET_LABEL = "staging"
CHAIR_PROMPT_NAME = "resumeflow-chair"
TECH_PROMPT_NAME = "resumeflow-tech-review"
HR_PROMPT_NAME = "resumeflow-hr-review"

CHAIR_INSTRUCTIONS = """\
역할: 채용 위원장
지원 직무: {target_role}

승인된 실무 평가 기준:
{role_criteria}

승인된 HR 평가 기준:
{hr_criteria}

두 기준에 따라 실무와 HR이 제시한 근거와 이견을 정리한다.
직무나 평가 기준이 비어 있으면 '평가 기준 확인 필요'라고 표시한다.
근거가 충돌하면 양측의 근거를 모두 남긴다. 조율 여부와 횟수는 그래프가 결정한다.
{common_rules}
"""


def _registration_messages(instructions: str, user_message: str) -> list[dict[str, str]]:
    # 등록할 때는 Langfuse의 이중 중괄호를 사용한다.
    instructions = instructions.replace("{common_rules}", COMMON_REVIEW_RULES.rstrip())
    instructions = instructions.replace("{", "{{").replace("}", "}}")
    user_message = user_message.replace("{", "{{").replace("}", "}}")

    return [
        {"role": "system", "content": instructions},
        {"role": "user", "content": user_message},
    ]


# Langfuse에 등록할 채팅 템플릿. 자리표시자는 실제 입력 없이 등록한다.
REGISTRATION_MESSAGES = {
    CHAIR_PROMPT_NAME: _registration_messages(CHAIR_INSTRUCTIONS, "심사 의견:\n{review_notes}"),
    TECH_PROMPT_NAME: _registration_messages(TECH_REVIEW_INSTRUCTIONS, RESUME_MESSAGE),
    HR_PROMPT_NAME: _registration_messages(HR_REVIEW_INSTRUCTIONS, RESUME_MESSAGE),
}


def load_staging_prompt(langfuse, prompt_name: str) -> ChatPromptTemplate:
    """튜터 예제와 같은 순서로 staging 채팅 프롬프트를 불러온다."""
    lf_prompt = langfuse.get_prompt(
        name=prompt_name,
        label=TARGET_LABEL,
        type="chat",
        cache_ttl_seconds=0,
    )
    messages = lf_prompt.get_langchain_prompt()
    prompt = ChatPromptTemplate.from_messages(messages)
    prompt.metadata = {"langfuse_prompt": lf_prompt}
    return prompt
