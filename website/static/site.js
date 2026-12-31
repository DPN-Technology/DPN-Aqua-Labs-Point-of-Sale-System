(()=>{const KEY='dpnAquaCart';const read=()=>{try{return JSON.parse(localStorage.getItem(KEY)||'[]')}catch{return[]}};const write=x=>{localStorage.setItem(KEY,JSON.stringify(x));counts()};const counts=()=>{const n=read().reduce((a,x)=>a+x.quantity,0);document.querySelectorAll('[data-cart-count]').forEach(e=>e.textContent=n)};document.addEventListener('click',e=>{const b=e.target.closest('[data-add-cart]');if(b){const id=Number(b.dataset.addCart),stock=Number(b.dataset.stock||0),name=b.dataset.name,price=Number(b.dataset.price||0);if(stock<=0)return;let c=read(),x=c.find(x=>x.product_id===id);if(x)x.quantity=Math.min(stock,x.quantity+1);else c.push({product_id:id,name,price,quantity:1,stock});write(c);b.textContent='Added ✓';setTimeout(()=>b.textContent='Add',900)}if(e.target.id==='clearCart'){write([]);renderCart()}});function money(v){return '$'+Number(v||0).toFixed(2)}function renderCart(){const host=document.getElementById('cartRows');if(!host)return;const c=read();host.innerHTML=c.length?'':'<div class="empty">Your cart is empty.</div>';c.forEach(x=>{const d=document.createElement('div');d.className='cart-row';d.innerHTML=`<img src="/media/product/${x.product_id}" alt=""><div><b>${escapeHtml(x.name)}</b><small>${x.stock} currently in stock</small></div><div class="qty-control"><button data-q="-1">−</button><b>${x.quantity}</b><button data-q="1">+</button></div><b class="line-total">${money(x.price*x.quantity)}</b><button class="remove">×</button>`;d.querySelectorAll('[data-q]').forEach(btn=>btn.addEventListener('click',()=>{x.quantity=Math.max(1,Math.min(x.stock,x.quantity+Number(btn.dataset.q)));write(c);renderCart()}));d.querySelector('.remove').addEventListener('click',()=>{write(c.filter(y=>y!==x));renderCart()});host.appendChild(d)});const total=c.reduce((a,x)=>a+x.price*x.quantity,0);const t=document.getElementById('cartTotal');if(t)t.textContent=money(total)}
function renderCheckout(){
	const host=document.getElementById('checkoutItems');if(!host)return;
	const c=read();host.innerHTML=c.map(x=>`<div class="order-lines"><div><span>${x.quantity} × ${escapeHtml(x.name)}</span><b>${money(x.price*x.quantity)}</b></div></div>`).join('')||'<p>Cart is empty.</p>';
	document.getElementById('checkoutTotal').textContent=money(c.reduce((a,x)=>a+x.price*x.quantity,0));
	const form=document.getElementById('checkoutForm'),pendingKey='dpnWebsiteOrderKey';let submitting=false;
	form?.addEventListener('submit',async e=>{
		e.preventDefault();if(submitting)return;
		const err=document.getElementById('checkoutError');err.textContent='';const cart=read();
		if(!cart.length){err.textContent='Your cart is empty.';return}
		const customer=Object.fromEntries(new FormData(form).entries());
		const payload={items:cart.map(x=>({product_id:x.product_id,quantity:x.quantity})),customer,fulfillment:customer.fulfillment,notes:customer.notes};
		let key;
		try{
			key=sessionStorage.getItem(pendingKey);
			if(!key){const bytes=new Uint8Array(16);crypto.getRandomValues(bytes);key=Array.from(bytes,value=>value.toString(16).padStart(2,'0')).join('');sessionStorage.setItem(pendingKey,key)}
		}catch{err.textContent='Unable to safely submit this order. Check browser storage and try again.';return}
		const button=form.querySelector('button[type="submit"]');submitting=true;if(button)button.disabled=true;
		try{
			const response=await fetch('/api/orders',{method:'POST',headers:{'Content-Type':'application/json','Idempotency-Key':key},body:JSON.stringify(payload)});
			const result=await response.json();
			if(!response.ok){
				const detail=typeof result.detail==='string'?result.detail:'Order could not be created.';
				err.textContent=detail==='Idempotency key was already used for a different order'?'The previous order may already have been placed. Contact the store before starting another order.':(response.status>=500?'Order status is unknown. Retry with the same details or contact the store.':detail);
				return;
			}
			write([]);sessionStorage.removeItem(pendingKey);location.href=result.redirect;
		}catch{err.textContent='Order status is unknown. Retry with the same details or contact the store before placing another order.'}
		finally{submitting=false;if(button)button.disabled=false}
	});
}
function escapeHtml(s){return String(s).replace(/[&<>'"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[c]))}counts();renderCart();renderCheckout();setInterval(async()=>{try{const r=await fetch('/api/catalog',{cache:'no-store'});if(r.ok){const x=await r.json();document.documentElement.dataset.storeRevision=x.revision;(x.products||[]).forEach(p=>{const card=document.querySelector(`[data-product-id=\"${p.id}\"]`);if(!card)return;const st=card.querySelector('[data-live-stock]'),pr=card.querySelector('[data-live-price]'),btn=card.querySelector('[data-add-cart]');if(st){st.textContent=`${p.quantity} in stock`;st.classList.toggle('out',p.quantity<=0);st.classList.toggle('low',p.quantity>0&&p.quantity<=p.reorder_point)}if(pr)pr.textContent=money(p.price);if(btn){btn.dataset.stock=p.quantity;btn.dataset.price=p.price;btn.disabled=p.quantity<=0}})}}catch{}},5000)})();
