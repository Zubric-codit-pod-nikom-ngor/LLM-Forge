import os
import threading
import warnings

import pynvml
import tqdm
import winotify

os.environ["HF_HUB_DISABLE_PROGRESS_BARS"] = "1"
os.environ["DISABLE_TQDM"] = "1"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
os.environ["TOKENIZERS_PARALLELISM"] = "false"
os.environ["TF_CPP_MIN_LOG_LEVEL"] = "3"
warnings.filterwarnings("ignore")

import asyncio
import copy
import datetime
import json
import math
import pathlib
import shutil
import sys
import time
import huggingface_hub
from types import *
from typing import *
import transformers
import dataclasses
from collections.abc import Iterable
from huggingface_hub import ModelCard
import tempfile
import torch
import hashlib
import datetime
import shutil
from tkinter import filedialog
import tkinter as tk
import traceback
import functools
import subprocess
import psutil
import gc

from pynvml import (
    nvmlDeviceGetHandleByIndex,
    nvmlDeviceGetMemoryInfo,
    nvmlInit,
    nvmlShutdown,
)


nvmlInit()


def load_settings():
    try:
        with open(backed_up_path / "settings.json", "r") as file:
            global settings
            settings = json.load(file)
    except:
        backed_up_path.mkdir(exist_ok=True)
        obj = {
            "token": None,
            "UI": {
                "IS_SUPPORTING_VIEWPORT_RESIZE": False,
                "IS_DOCKING": False,
                "IS_EDITING": False,
                "WINDOW_WIDTH": 800,
                "WINDOW_HEIGHT": 600,
                "MAXIMIZED": False,
            },
            "EXTENSIONS": {},
        }

        with open(backed_up_path / "settings.json", "w") as file:
            json.dump(
                obj, file,
                indent=4
            )

        return obj

    return settings

def pass_current_settings(): return settings

def update_setting(path, value):
    settings[path] = value
    return settings

def save_settings():
    backed_up_path.mkdir(exist_ok=True)
    with open(backed_up_path / "settings.json", "w") as file:
        json.dump(settings, file, indent=4)

def update_ui_setting(path, value):
    settings["UI"][path] = value
    return settings

def get_path_map():
    try:
        (backed_up_path / "essential").mkdir(exist_ok=True, parents=True)
        with open(backed_up_path / "essential" / "path_map.json", "r") as file:
            maping = json.load(file)
        return maping
    except:
        with open(backed_up_path / "essential" / "path_map.json", "w") as file:
            file.write("{}")
        return {}

def map_path(path, value):
    global path_map
    path_map[value] = path
    (backed_up_path / "essential").mkdir(exist_ok=True, parents=True)
    with open(backed_up_path / "essential" / "path_map.json", "w") as file:
        json.dump(path_map, file, indent=4)

def audit_layouts():
    layouts_path = backed_up_path / "layouts"
    latest_backup = layouts_path / "latest"

    layouts_path.mkdir(parents=True, exist_ok=True)
    latest_backup.mkdir(parents=True, exist_ok=True)

    contents = os.listdir(latest_backup)
    if not contents:
        return True

    extensions = {pathlib.Path(name).suffix for name in contents}
    return extensions == {".html", ".json"}

def preserve_layout(html, js):

    layouts_path = (backed_up_path / "layouts") / "latest"
    layouts_path.mkdir(exist_ok=True, parents=True)

    with open(layouts_path / "config.json", "w") as file:
        json.dump(js, file, indent=4)

    with open(layouts_path / "main_container.html", "w") as file:
        file.write(html)

    return None

def load_lastest_layout():
    layouts_path = (backed_up_path / "layouts") / "latest"
    if not layouts_path.exists(): layouts_path.mkdir(exist_ok=True, parents=True)

    js_states = {}
    html_part = ""

    if len(os.listdir(layouts_path)) > 0 and audit_layouts():

        with open(layouts_path / "config.json", "r") as file:
            js_states = json.load(file)
        with open(layouts_path / "main_container.html", "r") as file:
            html_part = file.read()

    return {
        "JS_STATES": js_states,
        "HTML_PART": html_part
    }

def generate_time_hash():
    ctime = datetime.datetime.now()
    hash_ = hashlib.sha1(str(ctime).encode())
    hexed = hash_.hexdigest().upper()
    return hexed

def get_instance_vault():
    return list(model_instance_vault.keys())

def remove_instance(key):
    try:
        if key not in model_instance_vault:
            return [False, list(model_instance_vault.keys())]

        instance = model_instance_vault[key]
        target_model = instance.model
        del model_instance_vault[key]

        traced_key = None
        for k, v in loaded_models_vault.items():
            if v is target_model:
                traced_key = k
                break
        if traced_key is None:
            del instance.model
            return True

        loaded_models_usage_map[traced_key] -= 1

        try:
            del instance.model
        except: pass

        if loaded_models_usage_map[traced_key] <= 0:
            loaded_chat = loaded_models_vault.pop(traced_key)
            loaded_models_usage_map.pop(traced_key, None)
            try:
                from accelerate.hooks import remove_hook_from_module
                remove_hook_from_module(loaded_chat.model, recurse=True)
            except Exception:
                pass
            loaded_chat.model.cpu()
            del loaded_chat.model
            del loaded_chat.tokenizer
            del loaded_chat

        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
            torch.cuda.ipc_collect()

        return key not in model_instance_vault
    except Exception as err:
        return traceback.format_exc()

def generate_instance(
    top_p,
    top_k,
    do_sample,
    repetition_penalty,
    chat_template,
    thinking_type,
    token_limits,
    thinking_tokens,
    relative_path_map_field: str,
    existing_key: str = None
):
    if relative_path_map_field in loaded_models_vault.keys():
        model = loaded_models_vault[relative_path_map_field]
    else:
        model = load_downloaded_model(path_map[relative_path_map_field])
        loaded_models_vault[relative_path_map_field] = model
    if relative_path_map_field not in loaded_models_usage_map:
        loaded_models_usage_map[relative_path_map_field] = 0
    loaded_models_usage_map[relative_path_map_field] += 1

    new_instance = ModelInstance(
        top_p,
        top_k,
        do_sample,
        repetition_penalty,
        chat_template,
        thinking_type,
        token_limits,
        thinking_tokens,
        model
    )

    new_key = generate_time_hash()
    if existing_key: new_key = existing_key[:]
    model_instance_vault[new_key] = new_instance

    return new_key

hf_api = huggingface_hub.HfApi()

current_process = psutil.Process()

backed_up_path = pathlib.Path("./backed_up").absolute()

settings: dict = load_settings()

path_map: dict = get_path_map()

download_traces = {}
_file_progress: dict[str, tuple[int, int]] = {}
_lock = threading.Lock()
_SIGNIFICANT_BYTES = 1_000

model_instance_vault = {}
loaded_models_vault = {}
loaded_models_usage_map = {}
gpu_handlers = list(map(
    lambda i: nvmlDeviceGetHandleByIndex(i),
    range(pynvml.nvmlDeviceGetCount())
))

API_KEY = settings["token"]
huggingface_hub.login(
    API_KEY,
    skip_if_logged_in=True
)

if not audit_layouts(): shutil.rmtree(
    backed_up_path / "layouts"
)



def get_path_map(): return path_map

def write_path_map(model_name, path):
    path_map[model_name] = path

    with open(backed_up_path / "essential" / "path_map.json", "w") as file:
        json.dump(path_map, file, indent=4)

    return path_map

def preserve_path_map():
    with open(backed_up_path / "essential" / "path_map.json", "w") as file:
        json.dump(path_map, file, indent=4)

def get_model_download_size(id):
    repo_info = hf_api.model_info(repo_id=id, files_metadata=True)

    total_bytes = 0
    for sibling in repo_info.siblings:
        if any(sibling.rfilename.endswith(ext) for ext in ['.safetensors', '.bin', '.pt', '.pth', '.gguf']):
            total_bytes += sibling.size or 0

    return list(map(lambda i: ord(i), parse_size(total_bytes*8)))

def get_true_model_size(id):
    repo_info = hf_api.model_info(repo_id=id, files_metadata=True)

    total_bytes = 0
    for sibling in repo_info.siblings:
        if any(sibling.rfilename.endswith(ext) for ext in ['.safetensors', '.bin', '.pt', '.pth', '.gguf']):
            total_bytes += sibling.size or 0

    return total_bytes*8

def search(query: str, limit=-1) -> Iterable[huggingface_hub.ModelInfo]:
    results = hf_api.list_models(
        search=query,
        filter="text-generation",
        sort="downloads",
        limit=None if limit == -1 else limit
    )
    return results

def get_model_card(id):
    val = str(ModelCard.load(id))
    val = val[3:][val[3:].find("---"):]
    return list(map(lambda i: ord(i), val))

def iterate_for(item: Iterable, amount: int = 1):
    result = []
    for i,el in enumerate(item):
        if i >= amount:
            break
        result.append(el)
    return result

def parse_size(item: int | float):
    if item == 0: return str(item)+" Bits"
    namings = list("kmgtpezy".upper())
    byte_size = item/8
    if byte_size.is_integer(): byte_size = round(byte_size)
    else: byte_size = round(byte_size, 2)
    naming_iter = math.floor(math.log(byte_size, 1024))
    prefix = "" if (naming_iter == math.log(byte_size, 1024) or naming_iter == 0) \
        and byte_size == item//8 else "≈ "
    if naming_iter == 0 and math.floor(byte_size) > 0:
        return f"{prefix}{byte_size} Bytes"
    elif naming_iter == 0 and math.floor(byte_size) == 0:
        return f"{prefix}{item} Bits"
    elif naming_iter >= len(namings):
        return f"> 1024 YB"
    else:
        return f"{prefix}{round(item/(1024**naming_iter), 2)} {namings[naming_iter-1]}B"

def parse_amount(item: int | float):
    if item == 0: return item
    item = math.floor(item)
    namings = "K|Mil|Bil|Tril|Quad".split("|")
    thousands = item/1000
    by_namings = math.floor(math.log(thousands, 1000))
    if thousands < 1:
        return str(item)
    num_str = round(item/(1000**(by_namings+1)), 2)
    if num_str.is_integer(): num_str = round(num_str)
    return f"{str(num_str)} {namings[by_namings]}."

def to_jsonable(obj, _seen=None):
    if _seen is None:
        _seen = set()

    if obj is None or isinstance(obj, (str, int, float, bool)):
        return obj

    if isinstance(obj, (datetime.datetime, datetime.date, datetime.time)):
        return obj.isoformat()

    if isinstance(obj, dict):
        return {str(k): to_jsonable(v, _seen) for k, v in obj.items()}

    if isinstance(obj, (list, tuple, set, frozenset)):
        return [to_jsonable(v, _seen) for v in obj]

    if isinstance(obj, Iterable) and not isinstance(obj, (str, bytes, bytearray)):
        return [to_jsonable(v, _seen) for v in obj]

    oid = id(obj)
    if oid in _seen:
        return None

    _seen.add(oid)

    if dataclasses.is_dataclass(obj):
        data = {f.name: getattr(obj, f.name) for f in dataclasses.fields(obj)}
    elif hasattr(obj, "__dict__"):
        data = dict(vars(obj))
    else:
        data = {
            k: getattr(obj, k)
            for k in dir(obj)
            if not k.startswith("_")
        }

    return to_jsonable(data, _seen)

def jsonify(item):
    return json.dumps(to_jsonable(item), ensure_ascii=False)

def dejsonify(item: Any):
    return json.loads(item)

def parse_jsonified(item: dict):
    spawn_function = item["object"]
    positional_arguments = item["args"]
    keyword_arguments = item["kwargs"]
    result = globals()[spawn_function](*positional_arguments, **keyword_arguments)
    return result

def get_files(dir: str):
    comp = {}
    for file in os.scandir(dir):
        if not file.is_dir():
            with open(file.path, "r") as file_:
                conts = file_.read()
        comp[file.name] = {
            "isDir": file.is_dir(),
            "contents": None if file.is_dir() else conts
        }
    return comp

def download_status_snapshot(): return download_traces

def main():

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue

        try:
            dejsonified = dejsonify(line)
            result = parse_jsonified(dejsonified)
            print(jsonify(result), flush=True)

        except Exception as exc:
            print(
                jsonify({
                    "error": str(exc),
                    "type": type(exc).__name__,
                }),
                flush=True,
            )



class MessageFields:

    class Roles:
        TOOL = "tool"
        SYSTEM = "system"
        USER = "user"
        ASSISTANT = "assistant"

    def generic_user_message(self, contents):
        return {
            "role": MessageFields.Roles.USER,
            "content": contents
        }

    def generic_context_setting_message(self, context):
        return {
            "role": MessageFields.Roles.SYSTEM,
            "content": context
        }

    def generic_raw_output_supply(self, output):
        return {
            "role": MessageFields.Roles.TOOL,
            "content": output
        }

    def generic_assistant_answer_response(self, responce):
        return {
            "role": MessageFields.Roles.ASSISTANT,
            "content": responce
        }

class InferenceChat:

    def __init__(self):
        self.messages = []
        self.name: str = None
        self.client: huggingface_hub.InferenceClient = None
        self.token_limits = 100

    def back_up(self):
        # TODO
        pass

    def file_up(self, message, stream: bool = False):
        self.messages.append(message)
        if stream:
            def wrapper():
                new_stream = self.client.chat.completions.create(
                    self.messages, stream=stream, model=self.client.model
                )

                for chunk in new_stream:
                    yield chunk

                print(new_stream)
                print(vars(new_stream))

            return wrapper()
        else:
            return self.client.chat.completions.create(
                self.messages, stream=stream, model=self.client.model
            )

# TODO pls just finish the memory cleanup for unloaded instances :(

class LoadedModelChat:

    def __init__(self, tokenizer, model, token_limits=100, temperature=1, top_p=0.9, repetition_penalty=1.05, chat_template=None, think_tokens=100, can_think=False, top_k=None, do_sample=None):
        self.tokenizer = tokenizer
        self.model = model
        self.messages = []
        self.name = ""
        self.token_limits = token_limits
        self.think_tokens = think_tokens
        self.temperature = temperature
        self.top_p = top_p
        self.repetition_penalty = repetition_penalty
        self.chat_template = chat_template
        self.enable_thinking = False,
        self.can_think = can_think
        self.top_k = top_k
        self.do_sample = do_sample
        # TODO Implement name generation

    def __str__(self):
        return "LoadedModelChat(name="+self.name+"...)"

    def file_up(self, message, depth=0):
        self.messages.append(
            message
        )

        extra_unpack = {
            "do_sample": self.do_sample,
            "top_k": self.top_k
        }

        while None in extra_unpack.values():
            extra_unpack.pop(
                list(extra_unpack.keys())[
                    list(extra_unpack.values()).index(None)
                ]
            )

        if not self.tokenizer.chat_template:
            self.tokenizer.chat_template = """
{% for message in messages %}
  {% if message['role'] == 'user' %}
    {{ '<bos><user>' + message['content'].strip() + '<bot>' }}
  {% elif message['role'] == 'assistant' %}
    {{ message['content'].strip() + '<eos>' }}
  {% endif %}
{% endfor %}
        """ if not self.chat_template else self.chat_template

        prompt = self.tokenizer.apply_chat_template(
            self.messages,
            tokenize=False,
            add_generation_prompt=True,
            enable_thinking=self.enable_thinking
        )

        if self.enable_thinking and not self.can_think:
            prompt+="<think>Here i will write my thinking process. Here it goes: "

        inputs = self.tokenizer(
            [prompt], return_tensors="pt"
        ).to(self.model.device)

        if self.enable_thinking and not self.can_think:
            with torch.no_grad():
                think_generated = self.model.generate(
                    **inputs,
                    max_new_tokens=self.think_tokens+inputs["input_ids"].shape[-1],
                    temperature=self.temperature,
                    top_p=self.top_p, repetition_penalty=self.repetition_penalty,
                    pad_token_id=self.tokenizer.eos_token_id,
                    eos_token_id=self.tokenizer.eos_token_id,
                    stop_strings=["</think>"],
                    tokenizer=self.tokenizer,
                    **extra_unpack
                )
                think_generated_text = self.tokenizer.decode(think_generated[0], skip_special_tokens=False)

                if "</think>" not in think_generated_text[think_generated_text.find("</think>")+10:]: think_generated_text+='\n</think>\n'
                think_generated_text+="\nAnd now i will give the answer to the user acording to my latest thoughts:\n"
                inputs = self.tokenizer(think_generated_text, return_tensors="pt").to(self.model.device)
                print(think_generated_text)
                print("-"*50)

        with torch.no_grad():
            ids = self.model.generate(
                **inputs,
                max_new_tokens = self.token_limits+inputs["input_ids"].shape[-1],
                temperature=self.temperature,
                top_p=self.top_p, repetition_penalty=self.repetition_penalty,
                pad_token_id=self.tokenizer.eos_token_id,
                eos_token_id=self.tokenizer.eos_token_id,
                tokenizer=self.tokenizer,
                **extra_unpack
            )

        prompt_length = inputs.input_ids.shape[-1]
        response_tokens = ids[0][prompt_length:]

        response = self.tokenizer.decode(response_tokens, skip_special_tokens=True)
        extras=""
        if self.enable_thinking and not self.can_think:
            extras=(
                think_generated_text[think_generated_text.rfind("<think>"):]+"</think>" if "</think>" not in think_generated_text else \
                think_generated_text[think_generated_text.rfind("<think>"):(think_generated_text.rfind("</think>")+8)])+\
                "\n"

        self.messages.append(
            MessageFields().generic_assistant_answer_response(
                extras+response
            )
        )

    def discard(self):
        return self.messages[-1]["content"]

    def back_up(self):
        # TODO
        pass

class ModelInstance:
    def __init__(
        self,
        top_p,
        top_k,
        do_sample,
        repetition_penalty,
        chat_template,
        thinking_type,
        token_limits,
        thinking_tokens,
        loaded_model: LoadedModelChat,
    ):
        self.top_p = top_p
        self.top_k = top_k if do_sample else None
        self.do_sample = True if top_k else do_sample
        self.enable_thinking = True if thinking_type else False
        self.thinking_type = thinking_type
        self.thinking_tokens = thinking_tokens
        self.token_limits = token_limits
        self.chat_template = chat_template
        self.repetition_penalty = repetition_penalty
        self.model = loaded_model

    def __iter__(self):
        for key,val in vars(self).items():
            yield key, val

class ThinkingType:
    NONE = 0
    LOW = 1
    MEDIUM = 2
    HIGH = 3
    MAX = 4

class CustomTqdmCapturer(tqdm.tqdm):
    def __init__(self, *args, modelName, **kwargs):
        super().__init__(*args, **kwargs)
        self.modelname = modelName

    def display(self, msg=None, pos=None):
        pass

    def is_significant(self):
        return _SIGNIFICANT_BYTES <= self.total*8 and bool(self.total)

    def _publish(self):
        if not self.is_significant(): return
        with _lock:
            done = sum(list(n)[0] for n in _file_progress.values())
            total = sum(list(t)[1] for t in _file_progress.values())
            percent = (done / total * 100.0) if total else 0.0
            download_traces[self.modelname] = percent

    def update(self, n=1):
        super().update(n)
        if self.total:
            with _lock:
                _file_progress[self.desc] = (self.n, self.total, n)
            self._publish()

    def close(self):
        if self.total:
            with _lock:
                _file_progress[self.desc] = (self.total, self.total, 0)
        super().close()
        self._publish()

    def __bool__(self):
        return True

    def __call__(self, *args, **kwargs):
        super().__init__(*args,**kwargs)
        return self



def has_inference(id):
    model_info = hf_api.model_info(id)
    return True if model_info.transformers_info.pipeline_tag else False, model_info.transformers_info.pipeline_tag

def inference_client_creation(model_id):
    return huggingface_hub.InferenceClient(
        model_id, api_key=API_KEY
    )

def create_inference_chat(model_id, context=None, token_limits=100):
    new_chat = InferenceChat()
    new_chat.token_limits = token_limits
    new_chat.client = inference_client_creation(
        model_id
    )

    generic_message = MessageFields()
    if context:
        if type(context) != str:
            for piece in context:
                new_chat.file_up(generic_message.generic_context_setting_message(
                    piece
                ))
        else:
            new_chat.file_up(generic_message.generic_context_setting_message(
                context
            ))

    return new_chat

def download_hf_model(model_id, path):
    with _lock:
        _file_progress.clear()
        download_traces[model_id] = 0.0

    huggingface_hub.snapshot_download(
        repo_id=model_id,
        local_dir=path,
        tqdm_class=functools.partial(CustomTqdmCapturer, modelName=model_id),
    )

    with _lock:
        download_traces[model_id] = 99.99

    loaded = load_downloaded_model(path)
    if not loaded.model.can_generate():
        os.rmdir(pathlib.Path(path).absolute())
        transformers.AutoModelForCausalLM.from_pretrained(
            model_id, cache_dir=path
        )

    with _lock:
        download_traces[model_id] = 100.00

def load_downloaded_model(model_path):
    model_path = pathlib.Path(model_path)

    model = transformers.AutoModelForCausalLM.from_pretrained(
        model_path, trust_remote_code=True,
        device_map="auto", torch_dtype="auto"
    )

    tokenizer = transformers.AutoTokenizer.from_pretrained(
        model_path
    )
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    model.eval()

    return LoadedModelChat(
        model=model,
        tokenizer=tokenizer,
    )

def chat_with_downloaded_model_from_an_instance(
    instance: ModelInstance,
    context:  Iterable = None
):
    return prepare_chat_with_downloaded_model(
        **instance,
        context=context
    )

def prepare_chat_with_downloaded_model(
    model,
    context            : Iterable       = None,
    deep_thinking      : bool           = False,
    token_limits       : int            = 100,
    thinking_tokens    : int            = 100,
    temperature        : float          = 0.75,
    top_p              : float          = 0.9,
    top_k              : int            = None,
    do_sample          : bool           = None,
    repetition_penalty : float          = 1.05,
    chat_template      : str            = None,
    thinking_type      : int | NoneType = ThinkingType.LOW
):
    model.token_limits = token_limits
    model.temperature = temperature
    model.top_p = top_p
    model.repetition_penalty = repetition_penalty
    model.chat_template = chat_template
    model.do_sample = do_sample
    model.top_k = top_k

    message_fields = MessageFields()

    if context:
        if type(context) == str:
            model.file_up(
                message_fields.generic_context_setting_message(
                    context
                )
            )
        else:
            for chunk in context:
                model.file_up(
                    message_fields.generic_context_setting_message(
                        chunk
                    )
                )

    if deep_thinking:
        can_think = "think" in model.tokenizer.chat_template or \
        "enable_thinking" in model.tokenizer.chat_template
        model.think_tokens = thinking_tokens
        model.enable_thinking = deep_thinking
        model.can_think = can_think
        if not can_think and thinking_type:
            model.messages.append(
                MessageFields().generic_context_setting_message(
                    "Before answering, think"+
                    " "+("briefly"if thinking_type==ThinkingType.LOW else \
                    "as much as you think is needed"if thinking_type==ThinkingType.MEDIUM else \
                    "hard"if thinking_type==ThinkingType.HIGH else "as greatly as you possibly can")+
                    ", write the thoughts, add <think> tag before your thought process and </think> tag right before the end."+
                    "\n Just a friendly reminder: this thinking process is just for you: you do not need to "+
                    "talk to the user, this will be after the thinking process, and you need to just focus on getting the task done."+
                    " After you're done with thinking, provide your answer right after the </think> tag as the user can't see"+
                    " your thinking process and will assume that you didn't answer at all. And remember: the contents of the"+
                    " thinking process is what you should recall for the user, tags are not visible, so just express the contents without the tags!"
                )
            )
        elif thinking_type:
            model.messages.append(
                MessageFields().generic_context_setting_message(
                    "Before answering, think" +
                    " "+("briefly" if thinking_type == ThinkingType.LOW else \
                    "as much as you think is needed" if thinking_type == ThinkingType.MEDIUM else \
                    "hard" if thinking_type == ThinkingType.HIGH else "as greatly as you possibly can")+"."
                )
            )

    return model

def download_process(model_name, path):
    download_hf_model(model_name, path)
    winotify.Notification(
        app_id="LLM Forge",
        title=f"Downloading {model_name} is finished!",
        msg=f'The downloading process of "{model_name}" into "{path}" has been finished',
        duration="long"
    ).show()

def JS_download_implementation(model_name, sizing):
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    path = filedialog.askdirectory(
        parent=root,
        title=f"Directory for {model_name} with at least {parse_size(sizing)} of space"
    )
    root.destroy()
    if path:
        path = pathlib.Path(path)
        root_path = path.parts[0]
        total,taken,free = shutil.disk_usage(root_path)
        if sizing > free:
            return [False, 1, parse_size(free).removeprefix("≈ ")]

        try:
            threading.Thread(target=download_process, args=(model_name, path,), daemon=True).start()
        except Exception as err: return [False, 2, traceback.format_exc()]

        return [True, 0, str(path.absolute()).replace("\\", "/")]

    else: return [False, 0, 0]

def get_hardware_stats():
    build = {
        "cpu": psutil.cpu_percent(),
        "ram": [
            [round(current_process.memory_info().rss),
             parse_size(round(current_process.memory_info().rss)).removeprefix("≈ ")],
            [psutil.virtual_memory().used, parse_size(psutil.virtual_memory().used - current_process.memory_info().rss).removeprefix("≈ ")],
            [psutil.virtual_memory().total, parse_size(psutil.virtual_memory().total).removeprefix("≈ ")]
        ],
        "vram": [
            [sum(map(lambda i:nvmlDeviceGetMemoryInfo(i).used,gpu_handlers)),
             parse_size(sum(map(lambda i:nvmlDeviceGetMemoryInfo(i).used,gpu_handlers))).removeprefix("≈ ")],
            [sum(map(lambda i:nvmlDeviceGetMemoryInfo(i).total,gpu_handlers)),
             parse_size(sum(map(lambda i:nvmlDeviceGetMemoryInfo(i).total,gpu_handlers))).removeprefix("≈ ")]
        ]
    }
    return build



if __name__ == "__main__":
    main()



# JS_download_implementation("Qwen/Qwen2.5-0.5B-Instruct", 0)
#
# input()

# model_id = "Qwen/Qwen2.5-0.5B-Instruct"
# # # model_id = "deepseek-ai/DeepSeek-OCR-2"
# model = prepare_chat_with_downloaded_model(
#     load_downloaded_model("./backed_up/essential/models/test"),
#     temperature=0.3,
#     deep_thinking=True,
#     thinking_type=ThinkingType.MAX,
#     thinking_tokens=1024
# )
# # # download_hf_model(model_id, "./backed_up/essential/models/qwen")
# # # model = load_downloaded_model("./backed_up")
# model.token_limits = 2048
#
# model.messages.append(
#     MessageFields().generic_context_setting_message(
#         "Respond like the user is 5 years old: slow and steady."
#     )
# )
#
# model.file_up(
#     MessageFields().generic_user_message(
#         "Hi! Can you please explain pressure in physics to me?",
#     )
# )
#
# print(model.discard())
# # print(model.messages)
#
# while True:
#     model.file_up(
#         MessageFields().generic_user_message(
#             input()
#         )
#     )
#     print(model.discard())
#     print(model.messages)