# Functional specification: batch traceability

| | |
|---|---|
| Author | Jabin Tasnim Khan Urmy |
| Version | 1.0, December 2026 |
| Status | Prototype with simulated data for a fictional production centre |

## 1. Problem

A production centre makes meat and delicatessen products and delivers them to 15 stores. One raw batch can end up in several products, and one product batch can go to many stores. When a supplier reports an unsafe batch, the quality team has to find every affected store before the product is sold.

European food law (Regulation 178/2002, Article 18) asks food businesses to know who supplied them and which businesses they supplied.

## 2. Goal

The quality team enters one raw batch number and gets a complete call list for the stores, without asking IT.

## 3. Users

| User | Needs |
|---|---|
| Quality team | Find affected stores, find the source of a complaint |
| Store manager | A clear list with product, batch and quantity to remove |
| Data owner in production | See which records are wrong and correct them in the source system |

## 4. Process

![Recall process](recall_process.png)

The chart is also available as an editable BPMN file, `recall_process.bpmn`.

## 5. Requirements

| No. | The system must | Accepted when | Test |
|---|---|---|---|
| R1 | List every delivery that contains a given raw batch | The list matches a separate calculation for 50 raw batches | `test_recall_matches_independent_calculation` |
| R2 | List the raw batches and suppliers behind a product batch | The raw weights add up to the product weight | `test_trace_back_covers_the_whole_batch` |
| R3 | Reject wrong records and keep the reason | All 42 planted errors are found with the right reason | `test_every_planted_error_is_found` |
| R4 | Never lose a delivery record | Loaded plus rejected records equal the source file | `test_no_delivery_is_lost` |
| R5 | Warn when a rejected record may belong to a recall | The record appears next to the call list | `test_recall_shows_rejected_deliveries_of_the_same_batch` |
| R6 | Allow the same files to be loaded again | A second load changes no numbers | `test_second_load_changes_nothing` |
| R7 | Export the call list | The list downloads as a CSV file | Checked by hand |
| R8 | Record which stores were called and have removed the product | The marks are still there after a new load | `test_confirmed_stores_survive_a_new_load` |

## 6. Data checks

| Record | Rejected when |
|---|---|
| Raw batch | The supplier is unknown or the quantity is not a positive number |
| Batch usage | A batch number is unknown or the raw batch had expired before production |
| Delivery | The number is a duplicate, the batch or store is unknown, the quantity is not a positive number, or the date is before production or after expiry |

A raw batch above 4 °C is not rejected. It is shown to the quality team, who decide.

## 7. Out of scope

Stock in the stores, sales to customers, product labels and a live connection to an ERP system.

## 8. Questions for the business

1. Which system holds the official batch number, the ERP or the production line?
2. How do stores confirm that a product was removed?
3. Who may start a recall outside working hours?
4. How long must batch records be kept?
