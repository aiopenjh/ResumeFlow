from dataclasses import replace

from langchain_core.messages import HumanMessage

from integrations.langfuse import (
    CHAIR_PROMPT_NAME, HR_PROMPT_NAME, TECH_PROMPT_NAME, load_staging_prompt,
)
from .schemas import StructuredChairSummary, StructuredOpinion
from .settings import OPENAI_API_MODEL


def build_model_inputs(base_inputs, *, model_factory, langfuse, target_role, role_criteria, hr_criteria):
    """승인된 모델 및 Langfuse 클라이언트를 주입하는 실행 경로를 준비한다."""
    if not target_role.strip() or not role_criteria.strip() or not hr_criteria.strip():
        raise ValueError("평가 기준 확인 필요")

    model = model_factory(model=OPENAI_API_MODEL)
    opinion_model = model.with_structured_output(StructuredOpinion)
    chair_model = model.with_structured_output(StructuredChairSummary)
    prompts = {
        "chair": load_staging_prompt(langfuse, CHAIR_PROMPT_NAME),
        "tech": load_staging_prompt(langfuse, TECH_PROMPT_NAME),
        "hr": load_staging_prompt(langfuse, HR_PROMPT_NAME),
    }
    prompt_versions = {}
    for role, prompt in prompts.items():
        prompt_versions[role] = prompt.metadata["langfuse_prompt"].version

    def review_messages(role, facts):
        prompt = prompts[role]
        if role == "tech":
            return prompt.format_messages(
                target_role=target_role, role_criteria=role_criteria, resume_text=facts["technical"]
            )

        return prompt.format_messages(
            target_role=target_role, hr_criteria=hr_criteria, resume_text=facts["compensation"]
        )

    def review(role, facts):
        messages = review_messages(role, facts)
        messages.append(HumanMessage(content="팀의 의견과 확인한 근거를 기록하세요. 근거가 부족하면 보류하세요."))
        opinion = opinion_model.invoke(messages)
        return opinion.model_dump()

    def respond(role, facts, own, peer, attempts):
        messages = review_messages(role, facts)
        messages.append(HumanMessage(content=(
            f"내 의견: {own['position']} / {own['reason']}\n"
            f"상대 의견: {peer['position']} / {peer['reason']}\n"
            f"조율 횟수: {attempts}회. 상대 근거에 답하고 팀 의견을 기록하세요."
        )))
        opinion = opinion_model.invoke(messages)
        return opinion.model_dump()

    def summarize(state):
        tech = state["tech_reply"]
        hr = state["hr_reply"]
        notes = f"실무 의견: {tech['reason']}\nHR 의견: {hr['reason']}"
        messages = prompts["chair"].format_messages(
            target_role=target_role, role_criteria=role_criteria, hr_criteria=hr_criteria, review_notes=notes
        )
        summary = chair_model.invoke(messages)
        return summary.summary

    return replace(base_inputs, review=review, respond=respond, summarize=summarize, prompt_versions=prompt_versions)
