import numpy as np
from .tensor import Tensor

class Module:
    def parameters(self):return []
    def to(self,device):
        for p in self.parameters():
            if device not in ('cpu','xpu'):raise ValueError('device')
            p.device=device
            p.grad=None
            p.version+=1
        return self

class Linear(Module):
    """Bias-free. Weight layout [input,output]."""
    def __init__(self,inputs,outputs,weight=None,seed=0):
        if weight is None:
            weight=np.random.default_rng(seed).normal(0,inputs**-0.5,(inputs,outputs))
        self.weight=Tensor(weight,requires_grad=True)
        if self.weight.shape!=(inputs,outputs):raise ValueError('weight shape')
    def __call__(self,x):return x@self.weight
    def parameters(self):return [self.weight]

class ReLU(Module):
    def __call__(self,x):return x.relu()

class Sequential(Module):
    def __init__(self,*layers):self.layers=layers
    def __call__(self,x):
        for layer in self.layers:x=layer(x)
        return x
    def parameters(self):
        return list(dict.fromkeys(p for layer in self.layers for p in layer.parameters()))

class HalfSquaredError(Module):
    def __call__(self,pred,target):
        delta=pred-target
        return (delta*delta).sum()*0.5
