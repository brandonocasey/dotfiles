---
name: grocery-cart
description: Fill the user's Walmart cart for the week from their usuals and their FamilyWall Shopping list, using the TakeHelm browser session. Use whenever the user asks to do the groceries, add their usual stuff, build or update the Walmart cart, restock, or add/remove/move items on the FamilyWall Shopping or Costco list, even if they only mention one of Walmart, FamilyWall, or TakeHelm. Never checks out.
---

# Grocery cart

Build the Walmart cart from two sources: Walmart's own "Your usuals" and the open items on the FamilyWall Shopping list. Then add the user's extras. Stop at a full cart. Placing an order is the user's step, so never open payment or press a place-order button. Checkout is not gated in settings or code; this rule is prose only.

## Access (TakeHelm)

- TakeHelm is an MCP server. If its tools are missing, call `mcp__takehelm__authenticate`, give the user the URL, and have them paste back the `localhost:.../callback?...` URL. Pass it to `mcp__takehelm__complete_authentication`. If the user declines the call, do not retry until they say so.
- Use the `groceries` session. It is usually paused: `start_session` first. It shows the one shared Brave browser. Logins live in that browser.
- Drive it with `execute` batches (click, type, key, scroll, wait) and read the screenshot each returns. `click`, `key` and the other single tools refuse the `shared-browser` session. `scroll` amount is 1 to 20.
- Never search for credentials. If FamilyWall or Walmart shows a sign-in page, send the user to `https://takehelm.koof.win/s/groceries/vnc` to sign in, then continue.
- Open pages in a new tab (`ctrl+t`, then type the URL) or with `ctrl+l` in the working tab. The user's other tabs may hold work. Do not close them.

## The browser lags

The shared browser sometimes freezes ("Waiting for the shared browser…") or applies clicks late. A late click on a stepper can change a quantity twice. So:

- After any batch that changes a quantity, wait 3 s and look at the screenshot before the next change.
- Treat the cart page (`https://www.walmart.com/cart`) as the truth. The header total is sometimes wrong for a few seconds.
- If a page looks frozen, wait 10 s or press F5. Do not keep clicking.
- Typing right after a click can lose the first letter, and `ctrl+a` can select the page. Click the search box, then `ctrl+a`, then type. Prefer a URL such as `https://www.walmart.com/search?q=...`.
- Escape closes a whole FamilyWall dialog, not just a dropdown.

## Steps

1. **Read the FamilyWall Shopping list.** Open `https://www.familywall.com/tasks.php?metaId=taskList/3259536_1557462`. Open items are on top. Completed items below are history. Zoom out (`ctrl+minus`) to read, and reset with `ctrl+0` before editing. If the list URL has changed, open Lists and pick Shopping.
2. **Add Walmart's usuals.** `https://www.walmart.com/my-items`, then "Your usuals" → "See items". This pre-selects about 50 items at Walmart's suggested quantities. Add them all, then fix quantities the user names. Report any quantity that looks high.
3. **Match each open FamilyWall item to a Walmart product.** Search it. Walmart marks past purchases ("Bought N times") and shows a stepper when the item is already in the cart. Choose in this order:
   1. a product the user has bought before;
   2. otherwise the top result, and say you guessed.
   Do not add something that is already in the cart. Raise its quantity only if the user asked.
4. **Do not guess these.** Ask the user, with the options, for items with no size, style or brand (socks), items that are a person's name plus a product, and brands with many variants where no past purchase exists. Skip things that Walmart does not sell or that are not products ("Costco", furniture) and list them in the report.
5. **Apply the user's changes** (see Known choices). Remove items from the cart on the cart page: `ctrl+f` the product name, then click Remove. Stepper minus clicks are less reliable.
6. **Move items between FamilyWall lists when asked** (for example Costco things). Open the item, then the ⋮ menu, then Edit, scroll down, open "Related list", pick the list, and press Save. Screenshot before picking: the dropdown puts recently used lists first, so positions change. Check the list counts afterwards. The category resets to Uncategorized on the Costco list.
7. **Check the cart page** and compare with the list.

## Known choices

These came from earlier runs. Reuse them, and update this section when the user changes one.

- Oat milk: bettergoods Extra Creamy Oat Milk, 59 fl oz (pink-topped carton), usually 4.
- Coconut: Great Value Organic Unsweetened Coconut Flakes, 7 oz, usually 2.
- Pasta: De Cecco Penne Rigate No.41, 16 oz, 6.
- Marshmallows: Dandies Vegan Vanilla, 10 oz. The list may say a quantity (for example ×5).
- Garlic: whole bulbs, the user asked for 10.
- Tomato sauce: Great Value 15 oz, 6 cans.
- Whisk: stainless only, no non-stick and no silicone.
- Bandages: BAND-AID Flexible Fabric, 100 count (rated 4.7).
- Diet Coke: a larger pack, not the 12-pack.
- Batteries and laundry soap: go to the Costco list in FamilyWall, not Walmart.
- Not available at Walmart: Field Roast holiday roast. Tell the user where else.
- Unresolved: which Native deodorant "Callan" uses (reddish; not Coconut & Vanilla).

## Replacements

Walmart sets substitutions at checkout, not in the cart. Do not go into checkout to set them unless the user asks. Entering checkout can reserve a pickup slot. Ask first.

## Report

One line with the result and cart total, then short lists: added, changed, skipped and why, moved lists, and what is still open on FamilyWall. Say where you checked it ("cart page at 9:55 pm") and that checkout was not started.
