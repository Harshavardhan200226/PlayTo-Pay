import { useState, useEffect } from 'react';
import { v4 as uuidv4 } from 'uuid';
import './App.css';

const API_BASE = 'http://localhost:8000/api/v1';
const MERCHANT_ID = '00000000-0000-0000-0000-000000000000'; // We'll set this in the seed script or let the backend fallback to the first

function App() {
  const [balance, setBalance] = useState({ available_balance: 0, held_balance: 0 });
  const [payouts, setPayouts] = useState([]);
  const [amount, setAmount] = useState('');
  const [bankAccount, setBankAccount] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const fetchDashboardData = async () => {
    try {
      const balRes = await fetch(`${API_BASE}/merchants/${MERCHANT_ID}/balance`, {
        headers: { 'X-Merchant-Id': MERCHANT_ID }
      });
      if (balRes.ok) {
        setBalance(await balRes.json());
      }

      const payoutsRes = await fetch(`${API_BASE}/payouts/list`, {
        headers: { 'X-Merchant-Id': MERCHANT_ID }
      });
      if (payoutsRes.ok) {
        setPayouts(await payoutsRes.json());
      }
    } catch (err) {
      console.error('Failed to fetch data', err);
    }
  };

  useEffect(() => {
    fetchDashboardData();
    const interval = setInterval(fetchDashboardData, 3000); // poll every 3s
    return () => clearInterval(interval);
  }, []);

  const handlePayoutSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    
    // Idempotency Key
    const idempotencyKey = uuidv4();

    try {
      const res = await fetch(`${API_BASE}/payouts`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-Merchant-Id': MERCHANT_ID,
          'Idempotency-Key': idempotencyKey
        },
        body: JSON.stringify({
          amount_paise: parseInt(amount),
          bank_account_id: bankAccount
        })
      });

      if (!res.ok) {
        const errData = await res.json();
        setError(errData.error || 'Failed to request payout');
      } else {
        setAmount('');
        setBankAccount('');
        fetchDashboardData();
      }
    } catch (err) {
      setError('Network error');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-gray-50 p-8 font-sans text-gray-900">
      <div className="max-w-4xl mx-auto space-y-8">
        
        <header className="flex items-center justify-between">
          <h1 className="text-3xl font-bold tracking-tight text-indigo-900">Playto Pay</h1>
          <div className="text-sm text-gray-500">Merchant Dashboard</div>
        </header>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          {/* Balance Card */}
          <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-6 flex flex-col justify-center">
            <h2 className="text-sm font-semibold text-gray-500 uppercase tracking-wider mb-2">Available Balance</h2>
            <div className="text-4xl font-bold text-gray-900 mb-4">
              ₹{(balance.available_balance / 100).toFixed(2)}
            </div>
            
            <h2 className="text-sm font-semibold text-gray-500 uppercase tracking-wider mb-1">Held Balance</h2>
            <div className="text-xl font-medium text-amber-600">
              ₹{(balance.held_balance / 100).toFixed(2)}
            </div>
          </div>

          {/* Payout Form */}
          <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-6">
            <h2 className="text-lg font-bold mb-4">Request Payout</h2>
            {error && <div className="mb-4 p-3 bg-red-50 text-red-700 rounded-lg text-sm">{error}</div>}
            
            <form onSubmit={handlePayoutSubmit} className="space-y-4">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Amount (in paise)</label>
                <input 
                  type="number" 
                  min="1"
                  required
                  className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-indigo-500 outline-none"
                  value={amount}
                  onChange={(e) => setAmount(e.target.value)}
                  placeholder="e.g. 50000 for ₹500"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Bank Account ID</label>
                <input 
                  type="text" 
                  required
                  className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-indigo-500 outline-none"
                  value={bankAccount}
                  onChange={(e) => setBankAccount(e.target.value)}
                  placeholder="bank_xxxxxxxx"
                />
              </div>
              <button 
                type="submit" 
                disabled={loading}
                className="w-full bg-indigo-600 text-white font-semibold py-2 px-4 rounded-lg hover:bg-indigo-700 transition disabled:opacity-50"
              >
                {loading ? 'Processing...' : 'Withdraw Funds'}
              </button>
            </form>
          </div>
        </div>

        {/* Payouts Table */}
        <div className="bg-white rounded-2xl shadow-sm border border-gray-100 overflow-hidden">
          <div className="px-6 py-4 border-b border-gray-100">
            <h2 className="text-lg font-bold">Recent Payouts</h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-gray-50 text-gray-500">
                <tr>
                  <th className="px-6 py-3 font-medium">ID</th>
                  <th className="px-6 py-3 font-medium">Amount</th>
                  <th className="px-6 py-3 font-medium">Bank Account</th>
                  <th className="px-6 py-3 font-medium">Status</th>
                  <th className="px-6 py-3 font-medium">Date</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {payouts.map(p => (
                  <tr key={p.id} className="hover:bg-gray-50 transition">
                    <td className="px-6 py-4 font-mono text-xs text-gray-500">{p.id.split('-')[0]}...</td>
                    <td className="px-6 py-4 font-medium">₹{(p.amount / 100).toFixed(2)}</td>
                    <td className="px-6 py-4 text-gray-600">{p.bank_account_id}</td>
                    <td className="px-6 py-4">
                      <span className={`px-2 py-1 rounded-full text-xs font-semibold
                        ${p.status === 'COMPLETED' ? 'bg-green-100 text-green-700' : ''}
                        ${p.status === 'FAILED' ? 'bg-red-100 text-red-700' : ''}
                        ${p.status === 'PROCESSING' ? 'bg-blue-100 text-blue-700' : ''}
                        ${p.status === 'PENDING' ? 'bg-yellow-100 text-yellow-700' : ''}
                      `}>
                        {p.status}
                      </span>
                    </td>
                    <td className="px-6 py-4 text-gray-500">
                      {new Date(p.created_at).toLocaleString()}
                    </td>
                  </tr>
                ))}
                {payouts.length === 0 && (
                  <tr>
                    <td colSpan="5" className="px-6 py-8 text-center text-gray-500">
                      No payouts yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>

      </div>
    </div>
  );
}

export default App;
