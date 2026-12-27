"""Keep only complete conversational turns in memory."""


def message(role, text):
    return {"role": role, "content": [{"text": text}]}


class Session:
    def __init__(self, backend):
        self.backend = backend
        self._history = []

    def reset(self):
        self._history.clear()

    def ask(self, prompt, emit=None):
        user = message("user", prompt)
        answer = self.backend.ask([*self._history, user], emit)
        if answer.complete:
            self._history.extend((user, message("assistant", answer.text)))
        return answer
