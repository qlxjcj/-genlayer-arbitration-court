# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
import json
from dataclasses import dataclass
from genlayer import *


@allow_storage
@dataclass
class Case:
    case_id: str
    filer: str
    respondent: str
    description: str
    evidence_urls: str
    status: str
    round: u256
    verdict: str
    reasoning: str
    timestamp: str
    category: str
    precedent_ids: str


class ArbitrationCourt(gl.Contract):
    cases: TreeMap[str, str]
    reputation: TreeMap[Address, u256]
    caseload: TreeMap[Address, u256]
    constitution: str
    precedents: TreeMap[str, str]

    def __init__(self):
        self.constitution = json.dumps({
            "name": "GenLayer Arbitration Court",
            "version": "2.0",
            "principles": [
                "Rulings must be based solely on evidence provided",
                "Both parties must be given equal consideration",
                "When evidence is insufficient, rule INCONCLUSIVE",
                "Precedent from similar cases should guide decisions",
                "The spirit of fair dealing shall prevail over technicalities"
            ],
            "appeal_threshold": 1,
            "categories": ["contract", "fraud", "service", "payment", "other"],
            "settlement_window": 48
        })

    def _adjudicate(self, description: str, evidence_urls: str, constitution: str, precedents_json: str) -> dict:
        def gather_and_rule() -> str:
            evidence_texts = []
            urls = json.loads(evidence_urls)
            for url in urls:
                try:
                    content = gl.get_webpage(url, mode="text")
                    evidence_texts.append(f"SOURCE {url}:\n{content[:3000]}")
                except Exception:
                    evidence_texts.append(f"SOURCE {url}: [could not fetch]")

            task = f"""
COURT CONSTITUTION:
{constitution}

PREVIOUS PRECEDENTS:
{precedents_json}

DISPUTE DESCRIPTION:
{description}

EVIDENCE:
{chr(10).join(evidence_texts)}

Respond ONLY in this JSON format:
{{
    "verdict": str,
    "reasoning": str,
    "confidence": int,
    "cited_precedent_ids": [str]
}}
"""
            result = gl.exec_prompt(task).replace("```json", "").replace("```", "")
            return json.dumps(json.loads(result), sort_keys=True)

        result_json = json.loads(gl.eq_principle_strict_eq(gather_and_rule))
        return result_json

    @gl.public.write
    def file_case(self, respondent: str, description: str, evidence_urls_json: str, category: str):
        sender = gl.message.sender_address
        case_id = str(len(self.cases) + 1)

        relevant_precedents = []
        for k, v in self.precedents.items():
            prec = json.loads(v)
            if prec["category"] == category:
                relevant_precedents.append(k)

        case = Case(
            case_id=case_id, filer=sender.as_hex,
            respondent=respondent, description=description,
            evidence_urls=evidence_urls_json, status="FILED",
            round=0, verdict="", reasoning="", timestamp=str(gl.message.timestamp),
            category=category, precedent_ids=json.dumps(relevant_precedents),
        )
        self.cases[case_id] = json.dumps(case.__dict__)

        if sender not in self.caseload:
            self.caseload[sender] = 0
        self.caseload[sender] += 1

    @gl.public.write
    def issue_ruling(self, case_id: str):
        case_data = json.loads(self.cases[case_id])
        if case_data["status"] not in ("FILED", "APPEALED"):
            raise Exception("Case not ready for ruling")

        case_data["status"] = "IN_PROGRESS"
        self.cases[case_id] = json.dumps(case_data)

        result = self._adjudicate(
            case_data["description"], case_data["evidence_urls"],
            self.constitution, json.dumps(dict(self.precedents.items())),
        )

        case_data["status"] = "RESOLVED"
        case_data["verdict"] = result["verdict"]
        case_data["reasoning"] = result["reasoning"]
        self.cases[case_id] = json.dumps(case_data)

        precedent = {
            "case_id": case_id, "category": case_data["category"],
            "verdict": result["verdict"], "reasoning": result["reasoning"][:200],
            "cited_ids": result.get("cited_precedent_ids", []),
        }
        self.precedents[case_id] = json.dumps(precedent)

        filer_addr = Address(case_data["filer"])
        if filer_addr not in self.reputation:
            self.reputation[filer_addr] = 0
        self.reputation[filer_addr] += 1

    @gl.public.write
    def appeal(self, case_id: str, new_evidence_urls: str):
        case_data = json.loads(self.cases[case_id])
        if case_data["status"] != "RESOLVED":
            raise Exception("Only resolved cases can be appealed")
        rules = json.loads(self.constitution)
        if case_data["round"] >= rules["appeal_threshold"]:
            raise Exception("Maximum appeals reached")

        case_data["evidence_urls"] = new_evidence_urls
        case_data["round"] += 1
        case_data["status"] = "APPEALED"
        self.cases[case_id] = json.dumps(case_data)

    @gl.public.view
    def get_case(self, case_id: str) -> str:
        return self.cases.get(case_id, "{}")

    @gl.public.view
    def get_precedent(self, case_id: str) -> str:
        return self.precedents.get(case_id, "{}")

    @gl.public.view
    def get_reputation(self, user: str) -> int:
        return self.reputation.get(Address(user), 0)

    @gl.public.view
    def get_caseload(self, user: str) -> int:
        return self.caseload.get(Address(user), 0)

    @gl.public.view
    def get_total_cases(self) -> int:
        return len(self.cases)

    @gl.public.view
    def get_constitution(self) -> str:
        return self.constitution

    @gl.public.view
    def get_cases_by_category(self, category: str) -> dict:
        result = {}
        for k, v in self.cases.items():
            data = json.loads(v)
            if data["category"] == category:
                result[k] = {"status": data["status"], "verdict": data["verdict"]}
        return result

    @gl.public.view
    def get_stats(self) -> dict:
        upheld = 0
        denied = 0
        inconclusive = 0
        for v in self.cases.values():
            data = json.loads(v)
            if data["status"] == "RESOLVED":
                if data["verdict"] == "UPHELD":
                    upheld += 1
                elif data["verdict"] == "DENIED":
                    denied += 1
                else:
                    inconclusive += 1
        return {
            "total_cases": len(self.cases),
            "upheld": upheld, "denied": denied, "inconclusive": inconclusive,
            "precedents": len(self.precedents),
        }
