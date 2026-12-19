from .backend import execute
from .tensor import quantize

class SGD:
    def __init__(self,params,lr=0.125):
        self.params=list(dict.fromkeys(params))
        if not self.params or any(p.parents or not p.requires_grad for p in self.params):
            raise ValueError('trainable leaf parameters required')
        if not 0<lr<128 or int(quantize(lr))==0:raise ValueError('learning rate')
        self.lr=lr
    def zero_grad(self):
        for p in self.params:p.zero_grad()
    def step(self, *, defer=False):
        active=[p for p in self.params if p.grad is not None]
        updates=[p-p.grad*self.lr for p in active]
        if defer:return dict(zip(active,updates))
        execute(updates,'sgd')
        for p,x in zip(active,updates):
            p._data=x._data.copy()
            p.version+=1

