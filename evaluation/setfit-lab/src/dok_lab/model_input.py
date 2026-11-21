"""Reject inputs that would lose evidence through silent encoder truncation."""


def model_inputs(model, indexed_texts):
    body = model.model_body
    accepted = []
    for index, text in indexed_texts:
        encoded = body.tokenizer(text, truncation=False, verbose=False)
        if len(encoded["input_ids"]) <= body.max_seq_length:
            accepted.append((index, text))
    return accepted, len(indexed_texts) - len(accepted)
