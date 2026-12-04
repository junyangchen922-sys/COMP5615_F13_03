import pytest

torch = pytest.importorskip("torch")
from scripts.demo_d01.capsules import segment_distance


@pytest.mark.parametrize("ends,expected", [
    ([[0,0,0],[1,0,0],[0,1,0],[1,1,0]], 1),
    ([[0,0,0],[1,0,0],[2,0,0],[3,0,0]], 1),
    ([[0,0,0],[1,0,0],[.5,-1,0],[.5,1,0]], 0),
    ([[0,0,0],[0,0,0],[0,1,0],[1,1,0]], 1),
    ([[0,0,0],[1,0,0],[.5,-1,2],[.5,1,2]], 2),
])
def test_capsule_distance_and_gradient(ends, expected):
    values = torch.tensor(ends, dtype=torch.float64, requires_grad=True)
    distance = segment_distance(*values)
    assert distance.item() == pytest.approx(expected, abs=1e-8)
    distance.backward()
    assert torch.isfinite(values.grad).all()


def test_penetration_gradient_moves_separated_segments_apart():
    p = torch.tensor([[0.,0,0],[1,0,0],[0,.01,0],[1,.01,0]], dtype=torch.float64, requires_grad=True)
    loss = torch.relu(.02 - segment_distance(*p)).square()
    loss.backward()
    assert p.grad[2:, 1].sum() < 0  # Gradient descent increases separation.
