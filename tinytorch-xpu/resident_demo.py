"""Trace the TinyTorch forward, reverse, SGD, and fresh inference graphs once."""
from tinytorch import Tensor,nn,optim,Session
def trace(session):
    d=session.device
    net=nn.Sequential(nn.Linear(3,2,[[.5,-.25],[.25,.5],[-.125,.25]]),nn.ReLU()).to(d)
    x=Tensor([[1,0,.5],[0,1,.5],[1,1,0],[-1,.5,1]],True,d)
    target=Tensor([[1,0],[0,1],[1,1],[0,.5]],device=d)
    w=net.parameters()[0]
    optimizer=optim.SGD(net.parameters(),lr=.125)
    optimizer.zero_grad()
    z=net.layers[0](x)
    z.retain_grad()
    y=net.layers[1](z)
    loss=nn.HalfSquaredError()(y,target)
    loss.backward(defer=True)
    updates=optimizer.step(defer=True)
    session.compile(dict(z=z,y=y,dz=z.grad,dw=w.grad,dx=x.grad,weight=w,loss=loss),
                    updates,dict(pred=net(x)))
    return w,x

if __name__=='__main__':
    import sys
    with Session(sys.argv[1] if len(sys.argv)>1 else 'cpu') as s:
        trace(s)
        pending=[s.submit(fetch=('loss',)) for _ in range(4)]
        pred=s.submit(training=False)
        print('loss',[f.result()['loss'].item()/256 for f in pending])
        print('prediction',pred.result()['pred']/256)
        for record in s.history:print(record)
