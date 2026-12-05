"""고정한 모델 입력을 JSONL로 생성하거나 로컬 Ollama에 보낸다."""
import argparse
import json
from urllib.request import Request, urlopen
from .evaluate import ROOT, embedding_jobs, read


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("job",choices=["prompts","embeddings","server"])
    cli.add_argument("--url",default="http://127.0.0.1:11439")
    cli.add_argument("--model",default="comfortforu-profile-test-31b")
    args=cli.parse_args()
    if args.job=="embeddings":
        jobs=embedding_jobs()
    else:
        instruction=(ROOT/"prompt.txt").read_text().strip()
        jobs=[dict(id=k,text=instruction+"\n\n"+"\n".join(f"{i}. {s}" for i,s in enumerate(cases,1)))
              for k,cases in read("cases.json")["profiles"].items()]
    responses={}
    for job in jobs:
        if args.job!="server":
            print(json.dumps(job,ensure_ascii=False))
            continue
        # 폰과 같은 문장·온도·생성 예산으로 요약하고, 모델 출력을 수정하지 않고 보관한다.
        body=dict(model=args.model,messages=[dict(role="user",content=job["text"])],think=False,stream=False,
                  options=dict(num_ctx=2048,num_predict=256,num_batch=128,num_gpu=99,temperature=0))
        req=Request(args.url.rstrip("/")+"/api/chat",data=json.dumps(body).encode(),headers={"Content-Type":"application/json"})
        with urlopen(req,timeout=600) as resp:
            value=json.load(resp)
        if value.get("done_reason")!="stop":raise RuntimeError(f"{job['id']}: {value.get('done_reason')}")
        responses[job["id"]]=value["message"]["content"]
    if args.job=="server":print(json.dumps(responses,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
