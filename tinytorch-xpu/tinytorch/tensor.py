"""Small 2D Q8.8 tensor graph with reverse-mode differentiation."""
import numpy as np
from .backend import execute,topo

def quantize(value):
    a=np.asarray(value,dtype=np.float64)
    if not np.isfinite(a).all():
        raise ValueError('finite input required')
    return np.clip(np.rint(a*256),-32768,32767).astype(np.int16)

def shape_ok(shape):
    if len(shape)!=2 or not all(1<=i<=255 for i in shape) or shape[0]*shape[1]>8192:
        raise ValueError('expected rank 2, dimensions 1..255, at most 8192 elements')

class Tensor:
    def __init__(self,data,requires_grad=False,device='cpu'):
        if device not in ('cpu','xpu'):
            raise ValueError('device')
        self._data=quantize(data)
        self.shape=self._data.shape
        shape_ok(self.shape)
        self.requires_grad=requires_grad
        self.device=device
        self.parents=()
        self.op='leaf'
        self.grad=None
        self.version=0
        self.versions=()
        self.flags=self.q=0
        self.k=1

    def _node(self,op,shape,*others,flags=0,k=1,q=0):
        shape_ok(shape)
        if any(x.device!=self.device for x in others):
            raise ValueError('mixed device')
        t=Tensor.__new__(Tensor)
        t.device=self.device
        t.parents=(self,)+others
        t.requires_grad=any(p.requires_grad for p in t.parents)
        t.shape,t.op,t.flags,t.k,t.q=shape,op,flags,k,q
        t.versions=tuple(p.version for p in t.parents)
        t.version=0
        t._data=t.grad=None
        return t

    def _binary(self,other,op):
        if not isinstance(other,Tensor) or self.shape!=other.shape:
            raise ValueError('equal matrix shapes required')
        return self._node(op,self.shape,other)

    def __add__(self,b):return self._binary(b,'add')
    def __sub__(self,b):return self._binary(b,'sub')
    def __mul__(self,b):
        if np.isscalar(b):
            return self._node('scale',self.shape,q=int(quantize(b)))
        return self._binary(b,'mul')
    __rmul__=__mul__
    def __matmul__(self,b):return self.mm(b)
    def mm(self,b,ta=False,tb=False):
        m,k=self.shape[::-1] if ta else self.shape
        l,n=b.shape[::-1] if tb else b.shape
        if l!=k:
            raise ValueError('matmul shape')
        return self._node('mm',(m,n),b,flags=int(ta)+2*int(tb),k=k)
    def relu(self):return self._node('relu',self.shape)
    def sum(self):return self._node('sum',(1,1))
    def retain_grad(self):self._retain=True
    def zero_grad(self):self.grad=None
    def raw(self):
        execute([self],'forward')
        return self._data.copy()
    def numpy(self):return self.raw().astype(np.float64)/256
    def item(self):return self.numpy().item()
    def to(self,device):return Tensor(self.numpy(),self.requires_grad,device)

    def _vjp(self,g):
        a,*rest=self.parents
        if self.op=='relu':return (a._binary(g,'mask'),)
        if self.op=='scale':return (g*(self.q/256),)
        if self.op=='sum':
            m,n=a.shape
            # Use GEMM to expand a scalar without host-side gradient math.
            left=Tensor(np.ones((m,1)),device=self.device)
            right=Tensor(np.ones((1,n)),device=self.device)
            return (left@g@right,)
        b=rest[0]
        if self.op=='mm':
            ta,tb=bool(self.flags&1),bool(self.flags&2)
            da=b.mm(g,ta=tb,tb=True) if ta else g.mm(b,tb=not tb)
            db=g.mm(a,ta=True,tb=ta) if tb else a.mm(g,ta=not ta)
            return da,db
        if self.op=='mul':return g*b,g*a
        if self.op=='add':return g,g
        if self.op=='sub':return g,g*(-1)
        raise ValueError('unsupported derivative')

    def backward(self, *, defer=False):
        if self.shape!=(1,1) or not self.requires_grad:
            raise ValueError('backward requires a scalar with gradients')
        order=topo([self])
        grads={self:Tensor([[1]],device=self.device)}
        leaves=[]
        for node in reversed(order):
            if node.versions!=tuple(p.version for p in node.parents):
                raise RuntimeError('a parameter changed after forward')
            if node not in grads:continue
            grad=grads[node]
            if getattr(node,'_retain',False) and node.parents:leaves.append(node)
            if not node.parents:
                if node.grad is not None:grads[node]=node.grad+grad
                leaves.append(node)
                continue
            for p,part in zip(node.parents,node._vjp(grad)):
                if p.requires_grad:
                    grads[p]=grads[p]+part if p in grads else part
        if defer:
            for x in leaves:
                x.grad=grads[x]
            return
        execute([self]+[grads[x] for x in leaves],'backward')
        for x in leaves:
            x.grad=Tensor(grads[x].numpy(),device=self.device)


