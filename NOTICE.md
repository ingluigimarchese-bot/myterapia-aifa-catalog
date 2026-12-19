# MyTerapia — catalogo pubblico AIFA

Dati: Agenzia Italiana del Farmaco (AIFA), Open Data, licenza CC BY 4.0, https://creativecommons.org/licenses/by/4.0/.
Fonte: https://www.aifa.gov.it/liste-dei-farmaci — https://drive.aifa.gov.it/farmaci/confezioni_fornitura.csv.
Il catalogo è un adattamento: conserva il codice AIC e proietta denominazione, descrizione e principio attivo; include confezioni autorizzate con esclusione della procedura Omeopatico. Non attesta disponibilità commerciale o appropriatezza terapeutica. Non contiene piani, prescrizioni, dati degli utenti, credenziali o codice dell'applicazione.

`catalog.json.gz` contiene una lista JSON di triple [AIC, denominazione*descrizione, principio attivo]. `manifest.json` indica hash SHA-256, conteggi, fonte e data della verifica. Per aggiornare in modo sicuro il workflow confronta lo schema e il contenuto con il catalogo precedente; se fallisce non effettua il commit.
