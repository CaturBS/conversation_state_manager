from .candidate_retrieval import ContextCandidateRetriever
from .dialog_act_recognizer import DialogActRecognizer
from .dictionary import PatternDictionary
from .pattern_detection import PatternDetector
from .status_evaluator import InterpretationStatusEvaluator

_dictionary = PatternDictionary()
_detector = PatternDetector(_dictionary)
_retriever = ContextCandidateRetriever()
_recognizer = DialogActRecognizer()
_evaluator = InterpretationStatusEvaluator()


def interpret(payload):
    """payload: current_message + conversation_context."""
    detected_patterns = _detector.detect(
        payload["current_message"]["text"]
    )
    payload["detected_patterns"] = detected_patterns
    retrieval = _retriever.retrieve(payload, detected_patterns)
    payload["candidates"] = retrieval["candidates"]
    recognition = _recognizer.recognize(payload)
    payload["dialog_acts"] = recognition["dialog_acts"]
    evaluation = _evaluator.evaluate(payload=payload)
    return {
        "detected_patterns": detected_patterns,
        "candidates": payload["candidates"],
        "dialog_acts": payload["dialog_acts"],
        "interpretation_status": evaluation.get(
            "interpretation_status"
        ),
        "method": "RULE",
        "evidence": evaluation.get("evidence", []),
    }
