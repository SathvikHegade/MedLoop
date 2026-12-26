# 💊 MedLoop
 
**A web app that tracks prescription refills from review to delivery, and works out the next reminder for each medicine separately.**
 
> [!WARNING]
> **Not production ready.** MedLoop runs locally with sample data. More implementation and verification are needed before real or clinical use.
 
## ⚙️ How it works, behind the scenes
 
**1. The clinic visit.** After treatment, the patient is prescribed medicines to keep taking. Clinic staff explain the refill service, the patient agrees, and staff record consent and upload the prescription. This sends it to their pharmacy partner for review.
*Behind the scenes:* the app saves the image and gives the prescription a version number.
 
**2. The pharmacy check.** Pharmacy staff receive the case. A pharmacist compares the text with the image, fixes mistakes and confirms how long each pack should last. The patient's details and delivery address are kept in the patient's record.
*Behind the scenes:* Tesseract reads the text, and LangGraph holds the review until the pharmacist decides.
 
**3. The refill offer.** Before a medicine runs out, the patient is offered a refill and can confirm, postpone, pause or decline.
*Behind the scenes:* a background worker finds the medicines that are due and creates the offer.
 
**4. The order.** Once the patient confirms, the order is placed according to the application's rules. Pharmacy staff then check the batch and expiry date and pack the medicine.
*Behind the scenes:* the server rechecks the offer, then creates the order and reserves stock together. If either fails, neither is saved.
 
**5. The delivery.** The delivery team records whether the parcel reached the patient. A failed attempt can be retried.
*Behind the scenes:* each handover or problem is stored in the order's history.
 
**6. The next cycle.** The next refill date moves forward only for medicine the patient received, and the loop starts again. 🔁
*Behind the scenes:* each medicine has its own run-out date.
 
> *In the local version, the patient is simulated and messages are not actually sent.*
 
## 🩺 What it is
 
**MedLoop is a web application for prescription fulfilment and recurring refill coordination.** It follows a patient's medicine from the clinic's prescription, through the pharmacy's checks and packing, to the delivery result, and then works out when the next refill is due.
 
It gives each team its part of one shared record:
 
- **Clinic:** records consent, submits prescriptions and answers pharmacy questions.
- **Pharmacy:** verifies the prescription, checks stock, batch and expiry, and packs the order.
- **Dispatch:** records the handover, delays, failed attempts and final outcome.
- **Managers and platform administrators:** manage staff, partners and organisations.
 
What makes it different:
 
- **Every medicine has its own schedule**, because packs run out on different days.
- **Only medicine actually received counts** towards the next refill date.
- **Each order traces back** to an approved prescription, a refill cycle and a stock batch.
 
Patients do not need to install an app. MedLoop coordinates refills; it does not diagnose, prescribe or check whether a medicine has been taken.
 
## ❤️ Why I built it
 
**It began with my grandfather.**
 
He has diabetes, and he depends on his tablets. He can get them only from the hospital pharmacy, which is around **50 km away**. Every time he needs more, or he runs out of tablets, he has to make that journey.
 
Watching this, I kept asking myself: *why should someone who is unwell have to travel so far for medicine the hospital already knows he needs?*
 
I built MedLoop to change that. The idea is simple: **the medicine should find its way to the patient, before it runs out.**
 
My grandfather is not the only one. Many older people cannot travel far, and some have no one to go for them. **No one should have to miss their medicine because of distance.** MedLoop is meant especially for them: to bring their regular tablets closer, so they can stay on their treatment without depending on a long journey.
 
I hope it can help both sides:
 
- **For patients:** fewer long, tiring journeys and less worry about running out.
- **For hospitals:** a clearer view of who needs a refill, what to prepare and whether it arrived.
 
## 🔄 How it works
 
```mermaid
flowchart TD
    A["1. Clinic uploads prescription"] --> B["2. Pharmacist checks it"]
    B --> C["3. Patient confirms refill"]
    C --> D["4. Pharmacy reserves and packs"]
    D --> E["5. Dispatch delivers"]
    E --> F{"Received?"}
    F -->|"Yes"| G["Update next refill date"]
    F -->|"No"| H["Keep date and retry"]
    H --> E
    G -->|"Next cycle"| C
```
 
In the local version, a simulator plays the patient.
 
### The one important rule
 
Start from the **later** of the old run-out date and the delivery date, then add the days received.
 
| Example: run-out date 16 July, 10-day pack | New run-out date |
|---|---|
| Arrives early, on 14 July | **26 July** |
| Arrives late, on 18 July | **28 July** |
| Never arrives | **16 July** (unchanged) |
 
Other medicines keep their own dates. For a partial delivery, only the packs received count, and the pharmacy reviews the rest. The app estimates supply and cannot tell whether the medicine was taken.
 
## 🛠️ How I built it
 
| Part | Tool | Job |
|---|---|---|
| Screens | React, TypeScript | What clinic, pharmacy and dispatch staff use |
| Server | Python, FastAPI | Checks who you are and whether the action is allowed |
| Database | PostgreSQL, psycopg | Stores prescriptions, stock, orders and deliveries |
| Background worker | Python | Handles reminders and waiting jobs |
| Text reading | Tesseract | Reads text from the prescription image |
| Review flow | LangGraph | Pauses for the pharmacist's decision, then continues |
 
### Problems I designed for
 
- **Two people want the last pack:** the stock record is locked briefly, so it cannot be promised twice.
- **Confirm is pressed twice:** only one order is created for each medicine's refill cycle.
- **A prescription is replaced:** an outdated copy cannot create a new order.
- **The worker stops:** pending notifications are saved and picked up later.
- **Someone opens another clinic's case:** access is checked against organisation and assignment.
 
## ✅ Outcome
 
- The complete refill process runs locally, across separate staff roles.
- A recorded handover changes only the delivered medicine's date.
- The RC5 records show **140 backend tests** and **5 frontend tests** passing.
 
I have not measured any effect on missed refills or delivery times in a real clinic.
 
## 💰 Subscription plans: money and time
 
> *A proposed business model with assumed figures, not measured results. Subscriptions, payments and the extra support features are not yet available.*
 
**Example:** a patient with diabetes lives 50 km from the hospital pharmacy and needs ₹500 of tablets each month. Both plans include the tablets.
 
| Plan (per month) | What the patient gets |
|---|---|
| **Basic, ₹600** | Refill reminders and delivery by someone already travelling to the town |
| **Care, ₹1,000** | Basic, plus reminder phone calls and priority delivery, for older people who need more help |
 
### Where each monthly payment goes
 
| Share | Basic | Care |
|---|---:|---:|
| Tablet supplier | ₹400 | ₹400 |
| Delivery person | ₹25 | ₹60 |
| Packing | ₹5 | ₹10 |
| Payment processing | ₹12 | ₹20 |
| MedLoop platform | ₹30 | ₹80 |
| Pharmacy staff and overheads | ₹50 | ₹180 |
| Reserve for retries and refunds | ₹10 | ₹50 |
| Pharmacy surplus | ₹68 | ₹200 |
| **Total** | **₹600** | **₹1,000** |
 
### Patient (per year)
 
| | Traditional | Basic | Care |
|---|---:|---:|---:|
| Tablets and subscription | ₹6,000 | ₹7,200 | ₹12,000 |
| Travel, food and lost wages | ₹9,000 | ₹0 | ₹0 |
| **Total** | **₹15,000** | **₹7,200** | **₹12,000** |
| **Saving** | | **₹7,800** | **₹3,000** |
| Time spent | 60 hours | 2 hours | 2 hours |
 
A patient who spends less than ₹750 per visit saves less, and may pay more than before. The benefit is then convenience and not having to depend on others.
 
### Profit for the hospital pharmacy: a full year with 100 patients
 
This table is from the **hospital pharmacy's side**: it shows the money patients pay, where it goes and what the pharmacy keeps. Each plan is shown as if all patients chose it. Refills completed rise from 1,000 to an assumed 1,150 out of 1,200 due.
 
| | Traditional | Basic | Care |
|---|---:|---:|---:|
| Refills completed | 1,000 | 1,150 | 1,150 |
| Patients pay the pharmacy | ₹5,00,000 | ₹6,90,000 | ₹11,50,000 |
| Tablet supplier | ₹4,00,000 | ₹4,60,000 | ₹4,60,000 |
| Delivery person | ₹0 | ₹28,750 | ₹69,000 |
| Packing | ₹0 | ₹5,750 | ₹11,500 |
| Payment processing | ₹0 | ₹13,800 | ₹23,000 |
| MedLoop platform | ₹0 | ₹34,500 | ₹92,000 |
| Pharmacy staff and overheads | ₹50,000 | ₹57,500 | ₹2,07,000 |
| Reserve | ₹0 | ₹11,500 | ₹57,500 |
| **Pharmacy surplus** | **₹50,000** | **₹78,200** | **₹2,30,000** |
 
Compared with the traditional way, the pharmacy keeps **₹28,200 more** on Basic and **₹1,80,000 more** on Care. Traditional staff and overheads are assumed to be ₹50 a refill. The Care figure depends on patients being able and willing to pay ₹1,000.
 
### Time saved for staff (per year)
 
- **Pharmacist:** 96 hours 40 minutes, at 8 minutes a refill instead of 15. Care plan phone calls would reduce this saving.
- **Doctor:** 30 hours 50 minutes, at 1 minute of refill queries instead of 3.
 
**Before real use:** tablets must not be sold above the legal maximum price, fees must be shown separately, and delivery must meet pharmacy rules on authorisation, sealed packaging and safe handling.
 
### The same patient when things do not go to plan
 
The current supply runs out on **16 July**.
 
| Situation | What MedLoop does | Why it helps with cost |
|---|---|---|
| Pack arrives 14 July | New run-out date is 15 August | Leftover medicine is still counted |
| Pack arrives 18 July | New run-out date is 17 August | The date reflects the real supply |
| Delivery fails | Date stays 16 July and a retry can be arranged | The shortage is visible early |
| Only 15 days' supply arrives on 14 July | New date is 31 July and the rest is reviewed | The missing medicine is not forgotten |
| Patient postpones the 11 July reminder by 7 days | Warns of a 2-day gap | Helps avoid an urgent trip |
| Confirm is pressed twice | One order only | No duplicate packing or delivery |
| Two people want the last pack | It cannot be reserved twice | No promise the pharmacy cannot keep |
| Prescription is replaced | The old version cannot create a new order | Fewer wrong parcels |
| Reservation expires before packing | Stock is returned | Medicine is not held idle |
| Notification worker stops | Pending jobs are saved for later | Reminders are not simply lost |
 
**In short:** MedLoop is designed to benefit both sides: patients save money and time, while the pharmacy can build trust and serve more refills. A real trial is needed to confirm this.
 
## 🚀 Run it locally
 
### Option 1: Windows, by double-clicking
 
You don't need to type any commands.
 
1. Open **Docker Desktop** from the Start menu and wait until it is running.
2. In File Explorer, open the `MedLoop-Test` folder inside your copy of the project.
3. Double-click **`Start MedLoop.cmd`**. Leave the black window open. The first start may take a few minutes.
4. When MedLoop opens in your browser, click **Staff sign in**.
5. In the black window, type **S** and press Enter. This copies the password.
6. In the browser, enter a username:
 
   | Role | Username |
   |---|---|
   | Clinic staff | `clinic` |
   | Pharmacy staff | `pharmacy` |
   | Delivery and dispatch staff | `ops` |
 
7. Click the password box, press **Ctrl + V**, then click **Sign in**.
 
**To try the patient view:** sign out, open **Need help signing in?** and choose **Open the patient simulator**. In the black window, type **P** and press Enter. Then paste into the access code box with **Ctrl + V**.
 
This works on the computer where MedLoop is set up. Use the sample records for practice.
 
### Option 2: Using commands
 
You need Git, Python 3.12 and Docker with Compose.
 
```bash
git clone https://github.com/SathvikHegade/MedLoop.git
cd MedLoop/MedLoop-Test
python setup_local.py start
```
 
Open the address the launcher prints and follow its sign-in instructions. Use sample records only.
 
## 🚧 What still needs work
 
- [ ] Deploy to Render with a managed Supabase database
- [ ] Connect real messaging, courier and payment services (currently simulated)
- [ ] Resolve security findings and complete deployment checks
 
---
 
Built by **T S Sathvik Hegade**
 
