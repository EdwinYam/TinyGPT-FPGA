import unittest
import numpy as np
from tinytorch import Tensor,nn,optim,profiles
from tinytorch.backend import lower

class Tests(unittest.TestCase):
    def test_transposes(self):
        a=np.arange(6).reshape(2,3)/8
        b=np.arange(12).reshape(3,4)/16
        for ta in (False,True):
            for tb in (False,True):
                x=Tensor(a.T if ta else a,True)
                y=Tensor(b.T if tb else b,True)
                z=x.mm(y,ta,tb)
                z.sum().backward()
                np.testing.assert_equal(z.numpy(),a@b)
                dx=np.ones((2,4))@b.T
                dy=a.T@np.ones((2,4))
                np.testing.assert_equal(x.grad.numpy(),dx.T if ta else dx)
                np.testing.assert_equal(y.grad.numpy(),dy.T if tb else dy)

    def test_branch(self):
        x=Tensor([[1,-2,0]],True)
        y=(x*x+x).sum()
        y.backward()
        np.testing.assert_equal(x.grad.numpy(),[[3,-3,1]])
        y.backward()
        np.testing.assert_equal(x.grad.numpy(),[[6,-6,2]])
        x.zero_grad()
        self.assertIsNone(x.grad)

    def test_multi_layer(self):
        model=nn.Sequential(nn.Linear(2,3,[[1,-1,0],[0,1,1]]),nn.ReLU(),
                            nn.Linear(3,1,[[1],[2],[-1]]))
        x=Tensor([[1,2]],True)
        y=model(x)
        y.sum().backward()
        self.assertEqual(y.item(),1)
        np.testing.assert_equal(x.grad.numpy(),[[-1,1]])
        np.testing.assert_equal(model.parameters()[1].grad.numpy(),[[1],[1],[2]])
        opt=optim.SGD(model.parameters())
        opt.step()
        with self.assertRaises(RuntimeError):y.sum().backward()
        opt.zero_grad()
        self.assertTrue(all(p.grad is None for p in model.parameters()))

    def test_errors(self):
        with self.assertRaises(ValueError):Tensor([[1]])@Tensor([[1],[2]])
        with self.assertRaises(ValueError):Tensor([[1]])+Tensor([[1]],device='xpu')
        with self.assertRaises(ValueError):Tensor([[1]]).backward()
        with self.assertRaises(ValueError):Tensor([[float("nan")]])
        with self.assertRaises(ValueError):Tensor(np.ones((129,64)))
        x=Tensor([[1]])
        for _ in range(256):x=x.relu()
        with self.assertRaises(ValueError):lower([x])

    def test_numerics(self):
        x=Tensor([[-128,127.99609375,0]],True)
        np.testing.assert_equal((x+x).raw(),[[-32768,32767,0]])
        x.relu().sum().backward()
        np.testing.assert_equal(x.grad.raw(),[[0,256,0]])
        self.assertEqual((Tensor([[-1/256]])*0.5).raw().item(),-1)

    def test_caching(self):
        x=Tensor([[2]],True)
        y=x*x
        self.assertEqual(y.item(),4)
        before=len(profiles)
        y.backward()
        self.assertEqual(x.grad.item(),4)
        self.assertEqual(len(profiles),before+1)

if __name__=='__main__':unittest.main()
