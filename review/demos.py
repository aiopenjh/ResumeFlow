from .graph import build_graph, ReviewInputs

CASES = {
    "in_band": {"technical": "가상 PDF 1쪽: API 구축 사례", "compensation": "within"},
    "negotiable": {"technical": "가상 PDF 1쪽: 테스트 자동화 사례", "compensation": "discuss"},
    "unresolved": {"technical": "가상 PDF 1쪽: 데이터 처리 사례", "compensation": "no_evidence"},
}

def verify(candidate_id):
    return CASES[candidate_id].copy()

def review(role, facts):
    if role == "tech":
        return {"position": "advance", "reason": facts["technical"]}
    position = "advance" if facts["compensation"] == "within" else "hold"
    return {"position": position, "reason": "처우 근거: " + facts["compensation"]}

def respond(role, facts, own, peer, attempts):
    # Scripted outcomes exercise graph routing; they do not model hiring policy.
    position = own["position"]
    if facts["compensation"] == "discuss" and attempts >= 1:
        position = "conditional"
    return {"position": position,
            "reason": f"{role} 응답 | 자기 의견: {own['position']} | 상대 근거 검토: {peer['position']} | 현재 의견: {position}"}

DEMO_INPUTS = ReviewInputs(verify, review, respond)

def main():
    graph = build_graph(DEMO_INPUTS)
    for candidate_id in CASES:
        result = graph.invoke({"candidate_id": candidate_id})
        print(f"{candidate_id}: {result['outcome']} / 조율 {result['reconciliation_attempts']}회"
              f" / 합의={result['is_consensus']}")

if __name__ == "__main__":
    main()
