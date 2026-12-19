from tinytorch import Tensor,nn,optim,profiles
import numpy as np
import sys
device=sys.argv[1] if len(sys.argv)>1 else 'cpu'
model=nn.Sequential(nn.Linear(3,2,[[.5,-.25],[.25,.5],[-.125,.25]]),nn.ReLU()).to(device)
x=Tensor([[1,0,.5],[0,1,.5],[1,1,0],[-1,.5,1]],True,device)
target=Tensor([[1,0],[0,1],[1,1],[0,.5]],device=device)
optimizer=optim.SGD(model.parameters(),lr=.125)
optimizer.zero_grad()
output=model(x)
loss=nn.HalfSquaredError()(output,target)
loss.backward()
print('loss',loss.item(),'dW',model.parameters()[0].grad.numpy())
optimizer.step()
print('new prediction',model(x).numpy())
for row in profiles:print(row)
