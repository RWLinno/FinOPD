import pytest
from finopd_studio.evaluation import evaluate

def test_t_plus_one_does_not_earn_pre_execution_return():
    # A close-t proposal executes at t+1, missing the 100->200 jump.
    m=evaluate([100,200,200,200],[1,1,1,1],0)
    assert m['CR']==0

def test_entry_and_terminal_liquidation_both_pay_cost():
    m=evaluate([100,100,100,100],[1,1,1,1],12.5)
    assert m['turnover']==2
    assert m['CR']==pytest.approx(((1-.00125)**2-1)*100)

def test_first_loss_counts_in_drawdown():
    m=evaluate([100,100,90,90],[1,1,1,1],0)
    assert m['MDD']==pytest.approx(10)
