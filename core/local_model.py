"""Optional backend to run Qwen2.5 without an HTTP server."""
import json


def chatml(prompt, message):
    return f"<|im_start|>system\n{prompt}<|im_end|>\n<|im_start|>user\n{message}<|im_end|>\n<|im_start|>assistant\n"


def load_gguf(path):
    # Optional in-process engine, same model and greedy decision between the two valid tokens.
    from llama_cpp import Llama, LlamaGrammar, LogitsProcessorList
    llm = Llama(model_path=str(path), n_ctx=1024, n_threads=6, n_gpu_layers=0, verbose=False)
    true_token, false_token = [llm.tokenize(v, add_bos=False) for v in (b"true", b"false")]
    if len(true_token) != 1 or len(false_token) != 1:
        raise ValueError("Se requiere el vocabulario Qwen2.5, con true y false de un token.")

    def limit_tokens(ids, scores):
        import numpy as np
        allowed = np.full_like(scores, -np.inf)
        for token in (true_token[0], false_token[0]):
            allowed[token] = scores[token]
        return allowed

    def respond(prompt, message, schema):
        tokens = llm.tokenize(chatml(prompt, message).encode(), add_bos=False, special=True)
        if schema["type"] == "boolean":
            result = llm.create_completion(tokens, max_tokens=1, temperature=0,
                                           logits_processor=LogitsProcessorList([limit_tokens]))
        else:
            grammar = LlamaGrammar.from_json_schema(json.dumps(schema), verbose=False)
            result = llm.create_completion(tokens, max_tokens=256, temperature=0, grammar=grammar)
        return json.loads(result["choices"][0]["text"])
    return respond
