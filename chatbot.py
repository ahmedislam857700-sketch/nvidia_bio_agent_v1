"""Small offline helper that answers questions about the supported formats."""
import re

def reply(message, descs, formats):
    m = (message or "").lower()
    found = [f for f in formats if re.search(rf"(?<![a-z]){re.escape(f.lower())}(?![a-z])", m)]
    if found:
        return "\n".join(f"{f}: {descs.get(f.upper(), 'A supported bioinformatics format.')}" for f in found)
    if "confidence" in m:
        return ("A rule match means the file has that format's standard signature. "
                "A model guess shows the model's own probability, which can be wrong.")
    if "accura" in m:
        return "Accuracy on real files has not been measured yet. The stored score comes from synthetic data."
    if "format" in m or "support" in m:
        return "Supported formats: " + ", ".join(formats)
    return "I can explain a format (try 'What is VCF?'), the confidence value, or list the supported formats."
