import json,re,pathlib
root=pathlib.Path('self16')
d=json.loads((root/'tokenizer.json').read_text(encoding='utf8'))
vocab=d['model']['vocab']
ranks={tuple(p.split() if isinstance(p,str) else p):i for i,p in enumerate(d['model']['merges'])}
def encode(s):
 result=[]
 assert re.fullmatch('[A-Za-z .,?]+',s)
 for w in re.findall(' ?[a-zA-Z]+|[.,?]+',s):
  pieces=list(w.replace(' ','Ġ'))
  while len(pieces)>1:
   i=min(range(len(pieces)-1),key=lambda i:ranks.get(tuple(pieces[i:i+2]),10**9))
   if tuple(pieces[i:i+2]) not in ranks:break
   pieces[i:i+2]=[''.join(pieces[i:i+2])]
  result.extend(vocab[p] for p in pieces)
 return result
def decode(ids):
 b=list(range(33,127))+list(range(161,173))+list(range(174,256))
 by={chr(i):i for i in b}
 by.update({chr(256+j):i for j,i in enumerate(i for i in range(256) if i not in b)})
 lookup={v:k for k,v in vocab.items()}
 lookup.update({t['id']:t['content'] for t in d['added_tokens']})
 return bytes(by[c] for i in ids for c in lookup.get(i,'?')).decode('utf8','replace')
if __name__=='__main__':
 texts=['The sun rises in the east.','She opened the door and smiled.','What is the capital of France?','A glass of water sat on the table.','The train arrived on time.','Birds fly south in winter.','I like to read before bed.','The sky was dark and cold.','We went for a walk outside.','My name is John.','This book belongs to my sister.','Can you help me with this?','He put the keys in his pocket.','The cat slept on the sofa.','Fresh bread smells good.','The baby started to cry.']
 lines=[]
 for s in texts:
  ids=encode(s);assert decode(ids)==s and len(ids)<=9,(s,ids)
  lines.append(' '.join(map(str,ids)))
 (root/'phrases.txt').write_text('\n'.join(texts)+'\n')
 (root/'tokens.txt').write_text('\n'.join(lines)+'\n')
 print(sum(len(line.split())-1 for line in lines))
