# Verbatim from Confucius4-R2T2 example.py @72b81be7 (Apache-2.0).
def is_last_token_chinese(new_asr_tokens: list) -> bool:
    """
    Determine whether the last element in new_asr_tokens is Chinese or English.
    Return True for Chinese and False for English.
    Return False if the list is empty.
    """
    if not new_asr_tokens:
        return False
    last = new_asr_tokens[-1]
    # Treat the token as Chinese if it contains any Chinese character
    for ch in last:
        if '\u4e00' <= ch <= '\u9fff':
            return True
    return False

