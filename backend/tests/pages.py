"""Small HTML pages used as fixtures (a thin shop page and a fuller competitor page)."""

THIN = """<!doctype html><html lang="en"><head><title>Midi Dresses | Your Store</title>
<meta name="description" content="Shop our range online."></head><body>
<header><nav><a href="/">Home</a><a href="/dresses">Dresses</a><a href="/sale">Sale menu link</a></nav></header>
<main><h1>Midi Dresses</h1>
<p>Buy midi dresses online. Shop midi dress styles now. Midi dress sale. Free shipping on every midi dress.</p>
<p>Midi dress, midi dress, buy midi dress online. Add to cart. Shop now. New arrivals midi dresses.</p>
<img src="a.jpg" alt="Red midi dress"><img src="b.jpg">
<a href="https://other.example.org/x">Partner</a></main>
<footer>Footer text about returns policy and contact details</footer>
<script>var tracking = "do not count me";</script></body></html>"""

FULL_PARAS = [
    "A midi dress sits between the knee and the ankle, which makes it one of the most flexible lengths to wear.",
    "For a wedding guest look, choose a midi dress in silk or satin and pair it with block heels and a clutch.",
    "Linen fabric keeps you cool in summer, while a knit midi dress layers well with boots in winter.",
    "Our size guide explains how to measure your bust, waist and hips so the dress fits the first time.",
    "How to style a midi dress for work: add a fitted blazer, keep jewellery simple and wear loafers.",
    "Petite shoppers can look for a slightly shorter hem, and tall shoppers for a longer drop at the back.",
    "Wrap styles flatter most shapes because the tie lets you adjust the waist exactly where you want it.",
    "Care is simple: wash cold, dry flat in the shade and steam rather than iron delicate fabrics.",
]

FULL = """<!doctype html><html lang="en"><head><title>Midi Dresses for Every Occasion</title>
<meta name="description" content="Find the right midi dress for weddings, work and weekends.">
<script type="application/ld+json">{{"@context":"https://schema.org","@type":"FAQPage","mainEntity":[]}}</script>
</head><body><nav><a href="/">Home</a></nav><main><article><h1>Midi dresses</h1>
<h2>Midi dress for a wedding guest</h2><p>{p0} {p1}</p>
<h2>Fabrics</h2><p>{p2}</p>
<h2>Size guide</h2><p>{p3}</p>
<h3>How to style a midi dress</h3><p>{p4} {p5}</p>
<h2>Frequently asked questions</h2><p>{p6} {p7}</p>
</article></main><footer>Footer</footer></body></html>""".format(**{f"p{i}": p for i, p in enumerate(FULL_PARAS)})
