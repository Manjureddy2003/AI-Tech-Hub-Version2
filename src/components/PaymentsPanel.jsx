import { useEffect, useMemo, useState } from 'react';
import { CheckCircleIcon, PaymentIcon } from './Icons';
import { useAuth } from '../context/AuthContext';
import './PaymentsPanel.css';

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '');

const fallbackProducts = [
  { id: 'roadmaps', name: 'Roadmaps', description: 'Role-focused AI learning roadmaps.', price_paise: 4900, target_view: 'roadmaps' },
  { id: 'resume-builder', name: 'Resume Builder', description: 'Build and export an ATS-ready resume.', price_paise: 4900, target_view: 'resume' },
  { id: 'ai-chatbot', name: 'AI Chatbot', description: 'Career questions and guided support.', price_paise: 0, target_view: 'chatbot' },
  { id: 'ai-products', name: 'AI Products', description: 'Explore packaged AI solutions.', price_paise: 0, target_view: 'products' },
  { id: 'ai-job-agent', name: 'AI Job Agent', description: 'Search, match, and track relevant jobs.', price_paise: 4900, target_view: 'job-agent' },
  { id: 'mentor-agent', name: 'Mentor Agent', description: 'Personalised career mentorship.', price_paise: 0, target_view: 'mentor-agent' },
];

let checkoutLoader;

function loadRazorpayCheckout() {
  if (window.Razorpay) return Promise.resolve();
  if (checkoutLoader) return checkoutLoader;
  checkoutLoader = new Promise((resolve, reject) => {
    const script = document.createElement('script');
    script.src = 'https://checkout.razorpay.com/v1/checkout.js';
    script.async = true;
    script.onload = resolve;
    script.onerror = () => reject(new Error('Razorpay checkout could not be loaded. Check your connection and try again.'));
    document.body.appendChild(script);
  });
  return checkoutLoader;
}

function formatPrice(pricePaise) {
  if (!pricePaise) return 'Free';
  return `₹${(pricePaise / 100).toLocaleString('en-IN')}`;
}

export default function PaymentsPanel({ onSelect, initialProductId = null, onPaymentVerified }) {
  const { user, authorizedFetch } = useAuth();
  const [products, setProducts] = useState(fallbackProducts);
  const [selectedIds, setSelectedIds] = useState([]);
  const [payments, setPayments] = useState([]);
  const [isLoading, setIsLoading] = useState(false);
  const [notice, setNotice] = useState(null);
  const [voucherCode, setVoucherCode] = useState('');
  const [voucherApplied, setVoucherApplied] = useState(false);

  const selectedProducts = useMemo(
    () => products.filter((product) => selectedIds.includes(product.id)),
    [products, selectedIds],
  );
  const totalPaise = selectedProducts.reduce((sum, product) => sum + product.price_paise, 0);
  const finalPaise = voucherApplied ? 0 : totalPaise;
  const paywallProduct = products.find((product) => product.id === initialProductId);

  const loadHistory = async () => {
    try {
      const response = await authorizedFetch(`${API_BASE_URL}/api/v1/payments/history`);
      if (!response.ok) return;
      const data = await response.json();
      setPayments(data.payments || []);
    } catch {
      // Purchase history is supplementary; checkout remains available.
    }
  };

  useEffect(() => {
    let ignore = false;
    const loadCatalog = async () => {
      try {
        const response = await authorizedFetch(`${API_BASE_URL}/api/v1/payments/catalog`);
        if (!response.ok) return;
        const data = await response.json();
        if (!ignore && data.products?.length) setProducts(data.products);
      } catch {
        // The matching local catalogue keeps the UI available during a backend restart.
      }
    };
    loadCatalog();
    loadHistory();
    return () => {
      ignore = true;
    };
  }, []);

  useEffect(() => {
    if (!initialProductId) return;
    setSelectedIds((current) => (
      current.includes(initialProductId) ? current : [...current, initialProductId]
    ));
    setNotice({
      type: 'info',
      text: `${products.find((product) => product.id === initialProductId)?.name || 'This tool'} requires payment before use.`,
    });
  }, [initialProductId, products]);

  const toggleProduct = (productId) => {
    setNotice(null);
    setVoucherApplied(false);
    setSelectedIds((current) => (
      current.includes(productId)
        ? current.filter((item) => item !== productId)
        : [...current, productId]
    ));
  };

  const applyVoucher = async () => {
    if (!selectedProducts.length || totalPaise <= 0) {
      setNotice({ type: 'error', text: 'Add at least one paid product before applying a voucher.' });
      return;
    }
    if (!voucherCode.trim()) {
      setNotice({ type: 'error', text: 'Enter a voucher code.' });
      return;
    }
    setIsLoading(true);
    setNotice(null);
    try {
      const response = await authorizedFetch(`${API_BASE_URL}/api/v1/payments/voucher/validate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ item_ids: selectedIds, voucher_code: voucherCode.trim() }),
      });
      const quote = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(quote.detail || 'Voucher could not be applied.');
      setVoucherApplied(Boolean(quote.valid && quote.amount === 0));
      setNotice({ type: 'success', text: 'Voucher applied. Your final price is ₹0.' });
    } catch (error) {
      setVoucherApplied(false);
      setNotice({ type: 'error', text: typeof error.message === 'string' ? error.message : 'Voucher code is invalid.' });
    } finally {
      setIsLoading(false);
    }
  };

  const handleCheckout = async () => {
    if (!selectedProducts.length) {
      setNotice({ type: 'error', text: 'Choose at least one product before continuing.' });
      return;
    }
    if (voucherApplied && totalPaise > 0) {
      setIsLoading(true);
      setNotice(null);
      try {
        const response = await authorizedFetch(`${API_BASE_URL}/api/v1/payments/voucher/redeem`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ item_ids: selectedIds, voucher_code: voucherCode.trim() }),
        });
        const redemption = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(redemption.detail || 'Voucher could not be redeemed.');
        await onPaymentVerified?.();
        setNotice({ type: 'success', text: 'Voucher redeemed—your selected tools are now unlocked.' });
        setSelectedIds([]);
        setVoucherCode('');
        setVoucherApplied(false);
        await loadHistory();
      } catch (error) {
        setVoucherApplied(false);
        setNotice({ type: 'error', text: typeof error.message === 'string' ? error.message : 'Voucher could not be redeemed.' });
      } finally {
        setIsLoading(false);
      }
      return;
    }
    if (totalPaise === 0) {
      setNotice({ type: 'success', text: 'These tools are free—no payment is needed.' });
      onSelect(selectedProducts[0].target_view);
      return;
    }

    setIsLoading(true);
    setNotice(null);
    try {
      await loadRazorpayCheckout();
      const response = await authorizedFetch(`${API_BASE_URL}/api/v1/payments/orders`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ item_ids: selectedIds }),
      });
      const order = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(order.detail || 'Could not start Razorpay checkout.');

      const checkout = new window.Razorpay({
        key: order.key_id,
        amount: order.amount,
        currency: order.currency,
        name: 'AI Tech Hub',
        description: order.item_names.join(', '),
        order_id: order.order_id,
        prefill: {
          name: user?.name || '',
          email: user?.email || '',
        },
        notes: {
          products: order.item_ids.join(','),
        },
        theme: {
          color: '#7c3aed',
          backdrop_color: 'rgba(5, 6, 10, 0.78)',
        },
        retry: { enabled: true },
        modal: {
          ondismiss: () => {
            setIsLoading(false);
            setNotice({ type: 'info', text: 'Checkout closed. Your cart is still saved.' });
          },
        },
        handler: async (paymentResult) => {
          try {
            const verifyResponse = await authorizedFetch(`${API_BASE_URL}/api/v1/payments/verify`, {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify(paymentResult),
            });
            const verification = await verifyResponse.json().catch(() => ({}));
            if (!verifyResponse.ok) throw new Error(verification.detail || 'Payment could not be verified.');
            await onPaymentVerified?.();
            setNotice({
              type: verification.payment.status === 'captured' ? 'success' : 'info',
              text: verification.payment.status === 'captured'
                ? `Payment successful—your selected tools are unlocked. Payment ID: ${verification.payment.payment_id}`
                : 'Payment is authorised and access will unlock as soon as Razorpay captures it.',
            });
            setSelectedIds([]);
            await loadHistory();
          } catch (error) {
            setNotice({ type: 'error', text: error.message });
          } finally {
            setIsLoading(false);
          }
        },
      });
      checkout.on('payment.failed', (event) => {
        setIsLoading(false);
        setNotice({
          type: 'error',
          text: event?.error?.description || 'The payment was not completed. Please try again.',
        });
      });
      checkout.open();
    } catch (error) {
      setIsLoading(false);
      setNotice({ type: 'error', text: error.message });
    }
  };

  return (
    <section className="payments-v1">
      {paywallProduct ? (
        <div className="payments-v1-paywall-alert" role="status">
          <PaymentIcon />
          <span>
            <strong>{paywallProduct.name} is a paid tool</strong>
            <small>Complete the ₹{paywallProduct.price_paise / 100} payment below to unlock it.</small>
          </span>
        </div>
      ) : null}
      <div className="payments-v1-intro">
        <div>
          <span className="payments-v1-kicker">BUILD YOUR TOOLKIT</span>
          <h2>Choose only what you need</h2>
          <p>Add tools to your cart and pay one combined total securely through Razorpay.</p>
        </div>
        <div className="payments-v1-secure">
          <PaymentIcon />
          <span><strong>Secure checkout</strong><small>Powered by Razorpay</small></span>
        </div>
      </div>

      <div className="payments-v1-layout">
        <div className="payments-v1-products" aria-label="Available AI Tech Hub products">
          {products.map((product) => {
            const selected = selectedIds.includes(product.id);
            return (
              <article key={product.id} className={`payments-v1-product ${selected ? 'is-selected' : ''}`}>
                <div className="payments-v1-product-top">
                  <span className="payments-v1-product-icon">
                    {selected ? <CheckCircleIcon /> : <PaymentIcon />}
                  </span>
                  <span className={product.price_paise ? 'payments-v1-price' : 'payments-v1-price is-free'}>
                    {formatPrice(product.price_paise)}
                  </span>
                </div>
                <h3>{product.name}</h3>
                <p>{product.description}</p>
                <button
                  type="button"
                  className={selected ? 'is-added' : ''}
                  aria-pressed={selected}
                  onClick={() => toggleProduct(product.id)}
                >
                  {selected ? 'Remove from cart' : 'Add to cart'}
                </button>
              </article>
            );
          })}
        </div>

        <aside className="payments-v1-cart">
          <div className="payments-v1-cart-heading">
            <div>
              <span>YOUR CART</span>
              <h3>{selectedProducts.length} {selectedProducts.length === 1 ? 'item' : 'items'}</h3>
            </div>
            {selectedProducts.length ? (
              <button type="button" onClick={() => setSelectedIds([])}>Clear</button>
            ) : null}
          </div>

          <div className="payments-v1-cart-items">
            {selectedProducts.length ? selectedProducts.map((product) => (
              <div key={product.id}>
                <span>{product.name}</span>
                <strong>{formatPrice(product.price_paise)}</strong>
              </div>
            )) : (
              <p>Your cart is empty. Select the tools you want to continue.</p>
            )}
          </div>

          <div className="payments-v1-voucher">
            <label htmlFor="payment-voucher">Have a voucher?</label>
            <div>
              <input
                id="payment-voucher"
                type="text"
                value={voucherCode}
                onChange={(event) => {
                  setVoucherCode(event.target.value);
                  setVoucherApplied(false);
                }}
                placeholder="Enter voucher code"
                autoComplete="off"
                spellCheck="false"
              />
              <button type="button" onClick={applyVoucher} disabled={isLoading || !voucherCode.trim()}>
                Apply
              </button>
            </div>
          </div>

          <div className="payments-v1-total">
            <span>{voucherApplied ? 'Subtotal' : 'Final price'}</span>
            <strong>{formatPrice(totalPaise)}</strong>
          </div>
          {voucherApplied ? (
            <>
              <div className="payments-v1-discount">
                <span>Voucher discount</span>
                <strong>−{formatPrice(totalPaise)}</strong>
              </div>
              <div className="payments-v1-total is-final">
                <span>Final price</span>
                <strong>{formatPrice(finalPaise)}</strong>
              </div>
            </>
          ) : null}

          {notice ? <div className={`payments-v1-notice is-${notice.type}`} role="status">{notice.text}</div> : null}

          <button
            type="button"
            className="payments-v1-pay"
            onClick={handleCheckout}
            disabled={isLoading || !selectedProducts.length}
          >
            {isLoading
              ? 'Please wait…'
              : voucherApplied
                ? 'Redeem voucher & unlock'
                : totalPaise > 0
                ? `Proceed to pay ${formatPrice(totalPaise)}`
                : 'Continue with free tools'}
            {!isLoading ? <span>→</span> : null}
          </button>
          <p className="payments-v1-payment-note">The payable amount is recalculated securely by our server.</p>
        </aside>
      </div>

      {payments.length ? (
        <div className="payments-v1-history">
          <div>
            <span className="payments-v1-kicker">PAYMENT HISTORY</span>
            <h3>Recent verified payments</h3>
          </div>
          <div className="payments-v1-history-list">
            {payments.slice(0, 5).map((payment) => (
              <div key={payment.order_id}>
                <span><strong>{payment.item_names.join(', ')}</strong><small>{new Date(payment.paid_at || payment.created_at).toLocaleDateString('en-IN')}</small></span>
                <span><strong>{formatPrice(payment.amount)}</strong><small>{payment.status}</small></span>
              </div>
            ))}
          </div>
        </div>
      ) : null}
    </section>
  );
}
