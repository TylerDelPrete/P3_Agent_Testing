"""Show safe diagnostic fields on the next guided Fable run."""
import datetime, io, json, os, re, sys, urllib.error, urllib.request
import experiment

def show_error(exc, raw):
    def clean(value):
        s = str(value)
        key = os.getenv("LLMPROXY_KEY")
        if key:
            s = s.replace(key, "[hidden]")
        s = re.sub(r"(?i)bearer\s+\S+|sk-[\w.-]+", "[hidden]", s)
        return " ".join(s.split())[:600]
    print(datetime.datetime.now(datetime.timezone.utc).isoformat(), "HTTP", exc.code, flush=True)
    for name, value in exc.headers.items():
        if name.lower() in ("retry-after","x-request-id","x-litellm-call-id","x-amzn-requestid") or name.lower().startswith(("x-ratelimit-","ratelimit-")):
            print(name, clean(value))
    try:
        data = json.loads(raw)
    except (ValueError,UnicodeError):
        data = None
    if isinstance(data,dict):
        error=data.get("error",data.get("detail",data))
        if isinstance(error,dict):
            for field in ("type","code","message","param"):
                if error.get(field) is not None:
                    print(field,clean(error[field]))
        else:
            print("detail",clean(error))
    else:
        print("No structured error returned.")
    sys.stdout.flush()

def main():
    original=urllib.request.urlopen
    def inspect(req,*args,**kwargs):
        try:
            return original(req,*args,**kwargs)
        except urllib.error.HTTPError as exc:
            raw=exc.read(16384)
            show_error(exc,raw)
            raise urllib.error.HTTPError(exc.url,exc.code,exc.reason,exc.headers,io.BytesIO(raw)) from None
    urllib.request.urlopen=inspect
    try:
        experiment.main()
    finally:
        urllib.request.urlopen=original

if __name__=="__main__":
    main()
