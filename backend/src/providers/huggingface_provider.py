import base64
from io import BytesIO

from huggingface_hub import InferenceClient
from huggingface_hub.errors import InferenceTimeoutError

from .base import ImageOutput, Provider, ProviderError
from .http import status_error


class HuggingFaceProvider(Provider):
    name = "huggingface"
    capabilities = frozenset({"text", "vision", "image"})

    def __init__(self, token: str | None, models: dict, timeout: float):
        self.token = token
        self.models = models
        self.timeout = timeout

    def model(self, capability):
        return self.models.get(capability)

    def _call(self, operation, **kwargs):
        if not self.token:
            raise ProviderError("configuration", "Configure HF_TOKEN on the backend or select another AI provider.")
        try:
            return getattr(InferenceClient(token=self.token, timeout=self.timeout), operation)(**kwargs)
        except (InferenceTimeoutError, TimeoutError):
            raise ProviderError("timeout", "Hugging Face took too long to respond.") from None
        except Exception as exc:
            response = getattr(exc, "response", None)
            if response is not None:
                raise status_error(self.name, response.status_code, response.headers) from None
            raise ProviderError("unavailable", "Hugging Face inference is unavailable. Check the model and provider configuration.") from None

    def _text(self, messages, max_tokens, temperature, *, structured=False, image=None):
        capability = "text"
        if image is not None:
            capability = "vision"
            encoded = base64.b64encode(image.data).decode("ascii")
            messages = [*messages[:-1], {"role": messages[-1]["role"], "content": [
                {"type": "text", "text": messages[-1]["content"]},
                {"type": "image_url", "image_url": {"url": f"data:{image.mime_type};base64,{encoded}"}},
            ]}]
        reply = self._call("chat_completion", model=self.model(capability), messages=messages,
                           max_tokens=max_tokens, temperature=temperature)
        return reply.choices[0].message.content if reply.choices else None

    def _image(self, prompt, *, aspect_ratio=None, image=None):
        result = self._call("text_to_image", prompt=prompt, model=self.model("image"))
        buffer = BytesIO()
        result.save(buffer, format="PNG")
        return ImageOutput(buffer.getvalue())

    def check_health(self):
        if not self.token:
            raise ProviderError("configuration", "Configure HF_TOKEN on the backend.")
        return super().check_health()
