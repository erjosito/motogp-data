"""
MotoGP Dashboard — Translation strings

Usage:
    from translations import get_translator
    t = get_translator("es")
    t("home")  # "Inicio"
"""

TRANSLATIONS = {
    "return_to_report": {"en": "Back to previous report", "es": "Volver al informe anterior", "it": "Torna al rapporto precedente"},
    "open_rider_report": {"en": "Open rider profile", "es": "Abrir perfil del piloto", "it": "Apri profilo del pilota"},
    "open_circuit_report": {"en": "Explore this circuit", "es": "Explorar este circuito", "it": "Esplora questo circuito"},
    "explore_season_report": {"en": "Explore a season championship", "es": "Explorar un campeonato de temporada", "it": "Esplora un campionato stagionale"},
    "navigation_error": {"en": "Cannot open this report context: {reason}", "es": "No se puede abrir este contexto de informe: {reason}", "it": "Impossibile aprire questo contesto del rapporto: {reason}"},
    "selected_record": {"en": "Selected source record", "es": "Registro de origen seleccionado", "it": "Record sorgente selezionato"},
    "select_source_race": {"en": "Select an exact race record", "es": "Seleccionar un registro de carrera exacto", "it": "Seleziona un record di gara esatto"},
    "open_race_report": {"en": "Open this race classification", "es": "Abrir la clasificación de esta carrera", "it": "Apri la classifica di questa gara"},
    "open_race_paddock": {"en": "Open this race in Paddock", "es": "Abrir esta carrera en Paddock", "it": "Apri questa gara in Paddock"},
    "contributing_records": {"en": "Contributing source records", "es": "Registros de origen que contribuyen", "it": "Record sorgente che contribuiscono"},
    "touch_source_controls": {
        "en": "On touchscreens, use the {controls} controls below for exact source selection. Native chart taps may fail to select the intended group.",
        "es": "En pantallas táctiles, usa los controles de {controls} para seleccionar el origen exacto. Los toques en el gráfico pueden no seleccionar el grupo deseado.",
        "it": "Su schermi touch, usa i controlli {controls} sotto per selezionare la sorgente esatta. I tocchi sul grafico possono non selezionare il gruppo desiderato.",
    },
    "source_page": {"en": "Source records page", "es": "Página de registros de origen", "it": "Pagina dei record sorgente"},
    "source_page_count": {"en": "Page {page}/{pages}; {total} contributing records in total (up to 50 per page).", "es": "Página {page}/{pages}; {total} registros en total (hasta 50 por página).", "it": "Pagina {page}/{pages}; {total} record totali (fino a 50 per pagina)."},
    "classic_grid_evidence_method": {"en": "These race-classification rows explain the qualifying-order proxy, not actual starting grids. Unclassified starters remain in the denominator; missing finishes and points remain missing. Grid positions are derived from validated Q1/Q2 orders; source_kind describes the race classification, not the qualifying inputs.", "es": "Estos resultados de carrera explican el orden aproximado de clasificación, no la parrilla real. Los participantes no clasificados permanecen en el denominador; las posiciones finales y los puntos ausentes siguen ausentes. Las posiciones aproximadas proceden de órdenes Q1/Q2 validados; source_kind describe el resultado de carrera, no los datos de clasificación.", "it": "Questi risultati di gara spiegano l'ordine indicativo delle qualifiche, non le griglie reali. I partenti non classificati restano nel denominatore; posizioni finali e punti mancanti restano mancanti. Le posizioni indicative derivano da ordini Q1/Q2 validati; source_kind descrive il risultato di gara, non i dati delle qualifiche."},
    "grid_source_threshold": {"en": "Source threshold (qualifying-proxy top Y)", "es": "Umbral de origen (top Y del orden aproximado)", "it": "Soglia sorgente (top Y dell'ordine indicativo)"},
    "grid_extra_source_metric": {"en": "Inspect a Grid heatmap cell or yearly point", "es": "Examinar una celda de parrilla o punto anual", "it": "Esamina una cella griglia o punto annuale"},
    "classic_grid_additional_evidence_method": {
        "en": "Heatmap cells have keyboard source selectors, not cell-click navigation. Frequency cells show exact grid/finish pairs, including empty filled-zero cells. Conversion and yearly-trend sources retain every qualifying-proxy starter in the denominator, with in_top_input marking the numerator; missing finishes and points stay missing. These derived values are not one raw classification.",
        "es": "Las celdas tienen selectores por teclado, no navegación por clic. Las frecuencias muestran pares exactos de parrilla/resultado, incluidas celdas vacías con cero. Las tasas y tendencias conservan todos los participantes del denominador; in_top_input marca el numerador. Resultados y puntos ausentes siguen ausentes. Los valores derivados no son un resultado único.",
        "it": "Le celle hanno selettori da tastiera, non navigazione al clic. Le frequenze mostrano coppie esatte griglia/arrivo, incluse celle vuote con zero. Conversioni e tendenze conservano tutti i partenti nel denominatore; in_top_input indica il numeratore. Arrivi e punti mancanti restano mancanti. I valori derivati non sono un singolo risultato.",
    },
    "grid_source_starters": {"en": "Denominator: recorded starters", "es": "Denominador: participantes registrados", "it": "Denominatore: partenti registrati"},
    "grid_source_in_top": {"en": "Numerator: classified finishes in top X", "es": "Numerador: resultados clasificados en el top X", "it": "Numeratore: arrivi classificati nella top X"},
    "grid_source_scope": {"en": "Qualifying-proxy top {grid} → classified finish top {finish}: {count}/{total} ({rate}).", "es": "Top {grid} del orden aproximado → resultado clasificado en el top {finish}: {count}/{total} ({rate}).", "it": "Top {grid} dell'ordine indicativo → arrivo classificato nella top {finish}: {count}/{total} ({rate})."},
    "classic_reliability_evidence_method": {"en": "These are current name-group race classifications, without a scoring or finished-session gate. Finished means INSTND only; all other unmapped statuses count as Other. The finish-rate denominator includes DNS and Other; the stacked chart excludes Other and requires three mapped records. Exact source rows, not a name lookup, determine navigation.", "es": "Son resultados de carrera del grupo de nombres actual, sin exigir puntos ni sesiones finalizadas. Finalizado significa solo INSTND; los estados no asignados cuentan como Otros. El denominador incluye DNS y Otros; el gráfico apilado excluye Otros y requiere tres registros asignados. La navegación usa filas exactas, no una búsqueda por nombre.", "it": "Sono risultati di gara del gruppo di nomi corrente, senza richiedere punti o sessioni concluse. Concluso significa solo INSTND; gli stati non associati contano come Altro. Il denominatore include DNS e Altro; il grafico impilato esclude Altro e richiede tre record associati. La navigazione usa righe esatte, non una ricerca per nome."},
    "reliability_year_sources": {"en": "Yearly finish-rate inputs", "es": "Datos de la tasa anual de finalización", "it": "Dati del tasso annuale di arrivo"},
    "circuit_pace_source_group": {"en": "Inspect a winning-pace year/name group", "es": "Examinar un grupo de año/nombre del ritmo ganador", "it": "Esamina un gruppo anno/nome del ritmo vincente"},
    "archive_source_inputs": {"en": "Archive cell source records", "es": "Registros de origen de la celda del archivo", "it": "Record sorgente della cella archivio"},
    "archive_select_standing": {"en": "Select a stored standing", "es": "Seleccionar una clasificación almacenada", "it": "Seleziona una classifica memorizzata"},
    "archive_source_method": {
        "en": "Keyboard sources match this availability cell, not a completeness or finality claim. Standings include every stored row without an is_final filter. Classification cells count finished RAC sessions; lap cells count all laps in finished sessions. Sector cells require all four raw sector fields, unlike the separate T1-only coverage diagnostic. No scoring, pit or valid-time filter is added.",
        "es": "Las fuentes por teclado corresponden a esta celda, no afirman integridad ni finalización. Las clasificaciones anuales incluyen cada fila sin filtro is_final. Los resultados cuentan sesiones RAC finalizadas; las vueltas cuentan todas las de sesiones finalizadas. Los sectores requieren los cuatro campos, a diferencia del diagnóstico separado de T1. No se filtran puntos, boxes ni tiempos válidos.",
        "it": "Le sorgenti da tastiera corrispondono a questa cella, senza affermare completezza o finalità. Le classifiche annuali includono ogni riga senza filtro is_final. I risultati contano sessioni RAC concluse; i giri contano tutti quelli di sessioni concluse. I settori richiedono tutti i quattro campi, diversamente dal diagnostico T1. Nessun filtro di punti, box o tempi validi.",
    },
    "circuit_speed_source_year": {"en": "Inspect a circuit-speed year", "es": "Examinar un año de velocidades del circuito", "it": "Esamina un anno di velocità del circuito"},
    "circuit_pace_evidence_method": {
        "en": "Complete RAC winner/non-pit inputs for the existing SQL year/name MIN(lap_time), not the cleaned-lap population. Missing times remain visible but do not enter MIN; minimum_input marks every tied SQL minimum. The yearly point is an aggregate, not one raw lap identity.",
        "es": "Datos completos del ganador RAC sin vueltas a boxes para el MIN(lap_time) SQL por año/nombre, no vueltas depuradas. Tiempos ausentes siguen visibles pero no entran en MIN; minimum_input marca todos los mínimos empatados. El punto anual es un agregado, no una vuelta única.",
        "it": "Dati completi del vincitore RAC senza giri ai box per MIN(lap_time) SQL per anno/nome, non giri filtrati. I tempi mancanti restano visibili ma non entrano in MIN; minimum_input indica tutti i minimi pari. Il punto annuale è un aggregato, non un singolo giro.",
    },
    "circuit_speed_evidence_method": {
        "en": "Every positive-speed RAC lap in the year contributes to the existing SQL maximum/average, including pit laps and missing lap times. maximum_input marks all maximum ties. Rider metadata is optional; no cleaned-lap or classification-result gate is added.",
        "es": "Cada vuelta RAC con velocidad positiva del año contribuye al máximo/promedio SQL, incluidas vueltas a boxes y tiempos ausentes. maximum_input marca todos los máximos empatados. Los metadatos del piloto son opcionales; no se añade un filtro de vueltas depuradas o resultados.",
        "it": "Ogni giro RAC con velocità positiva dell'anno contribuisce a massimo/media SQL, inclusi giri ai box e tempi mancanti. maximum_input indica tutti i massimi pari. I metadati del pilota sono facoltativi; nessun filtro di giri o risultati viene aggiunto.",
    },
    "reliability_year_cell": {"en": "Selected year's full denominator", "es": "Denominador completo del año elegido", "it": "Denominatore completo dell'anno scelto"},
    "reliability_year_eligibility": {"en": "All selected years (multi-year eligibility)", "es": "Todos los años elegidos (elegibilidad multianual)", "it": "Tutti gli anni scelti (idoneità pluriennale)"},
    "reliability_year_source_counts": {"en": "{year}: {finished}/{total} ({rate}); recorded race classifications in {years} selected seasons.", "es": "{year}: {finished}/{total} ({rate}); resultados de carrera registrados en {years} temporadas elegidas.", "it": "{year}: {finished}/{total} ({rate}); risultati di gara registrati in {years} stagioni scelte."},
    "classic_reliability_year_evidence_method": {
        "en": "Inspect heatmap cells with these selectors; cell-click navigation is not supported. Finished means INSTND only. DNS, Other and cancelled-session classifications remain in the denominator; missing points remain missing. All-selected-years mode exposes the records establishing the two-season eligibility filter. finished_input marks INSTND; cell_input marks the chosen year's denominator. An empty cell has no recorded inputs or rate, not a zero-percent result.",
        "es": "Examina las celdas con estos selectores; no admiten navegación por clic. Finalizado significa solo INSTND. DNS, Otros y resultados de sesiones canceladas permanecen en el denominador; puntos ausentes siguen ausentes. El modo de todos los años muestra los registros del filtro de dos temporadas. finished_input marca INSTND; cell_input marca el denominador del año. Una celda vacía no tiene registros ni tasa, no representa cero por ciento.",
        "it": "Esamina le celle con questi selettori; la navigazione al clic non è supportata. Concluso significa solo INSTND. DNS, Altro e risultati di sessioni annullate restano nel denominatore; punti mancanti restano mancanti. La modalità di tutti gli anni mostra i record del filtro di due stagioni. finished_input indica INSTND; cell_input indica il denominatore dell'anno. Una cella vuota non ha record né tasso, non indica zero per cento.",
    },
    "rel_source_all": {"en": "All outcomes (finish-rate denominator)", "es": "Todos los resultados (denominador)", "it": "Tutti gli esiti (denominatore)"},
    "rel_source_finished": {"en": "Finished (INSTND)", "es": "Finalizado (INSTND)", "it": "Concluso (INSTND)"},
    "rel_source_first_lap": {"en": "DNF Lap 1", "es": "DNF Vuelta 1", "it": "DNF Giro 1"},
    "rel_source_other": {"en": "Other", "es": "Otros", "it": "Altro"},
    "reliability_source_counts": {"en": "Finish-rate records: {finished}/{total} ({rate}); mapped stacked-chart records: {chart}.", "es": "Registros de finalización: {finished}/{total} ({rate}); registros asignados del gráfico: {chart}.", "it": "Record conclusi: {finished}/{total} ({rate}); record associati del grafico: {chart}."},
    "reliability_evidence_mismatch": {"en": "Source classifications do not match the displayed reliability aggregate. Refresh before selecting evidence; no source navigation is available for this mismatch.", "es": "Los resultados de origen no coinciden con el agregado mostrado. Actualiza antes de seleccionar registros; no hay navegación de origen para esta discrepancia.", "it": "I risultati sorgente non corrispondono all'aggregato visualizzato. Aggiorna prima di selezionare i record; la navigazione sorgente non è disponibile per questa discrepanza."},
    "contributing_record_count": {"en": "Exact contributing records: {count}", "es": "Registros que contribuyen: {count}", "it": "Record che contribuiscono: {count}"},
    "classic_constructor_evidence_method": {"en": "Selected-season RAC/SPR points from every recorded rider, not manufacturer top-finisher allocation. SQL constructor/rider-name groups determine membership; the average divides by those groups, including a missing-name group, while the displayed rider count excludes missing names. Missing points keep the total and average unavailable. Raw classification IDs, zero points and source metadata remain visible.", "es": "Puntos RAC/SPR de todos los pilotos registrados de la temporada, no la asignación al mejor piloto por fabricante. Los grupos de constructor/nombre de SQL determinan las filas; la media divide por esos grupos, incluidos los nombres ausentes, mientras el número de pilotos excluye nombres ausentes. Los puntos ausentes mantienen el total y la media no disponibles. Se conservan los ID, los ceros y los metadatos de origen.", "it": "Punti RAC/SPR di tutti i piloti registrati nella stagione, non l'assegnazione al miglior pilota per costruttore. I gruppi SQL costruttore/nome determinano le righe; la media divide per questi gruppi, inclusi i nomi mancanti, mentre il conteggio piloti esclude i nomi mancanti. Punti mancanti mantengono totale e media non disponibili. ID, zeri e metadati sorgente restano visibili."},
    "constructor_source_all": {"en": "All constructor rider-name groups", "es": "Todos los grupos de nombres del constructor", "it": "Tutti i gruppi di nomi del costruttore"},
    "classic_team_evidence_method": {
        "en": "Selected-season RAC/SPR classifications with positive points only, matching this team's existing rider-point total, not official team allocation. SQL team/rider-name groups assign membership; all rider UUIDs are disclosed. Zero, unavailable and negative scores are excluded. Missing-team groups are validated but are not chart buckets. Team progression has a separate input cohort.",
        "es": "Clasificaciones RAC/SPR de la temporada con puntos positivos, como el total existente de puntos de pilotos de este equipo, no la asignación oficial por equipo. Los grupos SQL de equipo/nombre asignan las filas; se muestran todos los UUID. Se excluyen ceros, puntos ausentes y negativos. Se validan los grupos sin equipo, pero no son grupos del gráfico. La progresión de equipos tiene entradas distintas.",
        "it": "Classifiche RAC/SPR della stagione con punti positivi, come il totale esistente dei punti dei piloti della squadra, non l'assegnazione ufficiale per squadra. I gruppi SQL squadra/nome assegnano le righe; tutti gli UUID sono mostrati. Zeri, punti mancanti e negativi sono esclusi. I gruppi senza squadra vengono validati ma non sono gruppi del grafico. La progressione delle squadre ha input distinti.",
    },
    "team_source_all": {"en": "All team rider-name groups", "es": "Todos los grupos de nombres del equipo", "it": "Tutti i gruppi di nomi della squadra"},
    "team_progression_source_point": {"en": "Inspect a team cumulative GP point", "es": "Examinar un punto acumulado de equipo/GP", "it": "Esamina un punto cumulativo squadra/GP"},
    "classic_team_progression_evidence_method": {
        "en": "Complete positive-point RAC/SPR inputs for this exact displayed team and every earlier chart GP, not official team allocation. SQL GP/date/team groups preserve raw spelling and session identities; the existing chart merges equal displayed GP/team labels and retains its original event order. Zero, negative and missing points remain excluded. A cumulative marker identifies the whole prefix, not one classification.",
        "es": "Entradas RAC/SPR completas con puntos positivos para este equipo exacto y todos los GP anteriores, no la asignación oficial por equipo. Los grupos SQL GP/fecha/equipo conservan nombres e identidades; el gráfico mantiene su unión de etiquetas GP/equipo y orden. Ceros, negativos y puntos ausentes siguen excluidos. El marcador identifica todo el prefijo, no un resultado.",
        "it": "Input RAC/SPR completi con punti positivi per questa squadra esatta e tutti i GP precedenti, non l'assegnazione ufficiale per squadra. I gruppi SQL GP/data/squadra conservano nomi e identità; il grafico mantiene l'unione delle etichette GP/squadra e l'ordine originale. Zeri, negativi e punti mancanti restano esclusi. Il punto identifica tutto il prefisso, non un risultato.",
    },
    "classic_championship_evidence_method": {
        "en": "Inputs cover the selected GP and every earlier chart GP: one exact displayed rider-name group for cumulative points, or all named riders used by the rank calculation (not just the plotted top-N). SQL complete-point GP/date/name/UUID groups determine membership; incomplete groups remain excluded, not zero scores. The existing chart fills absent groups with zero. RAC/SPR and restarted-session identities stay separate; official standings are independent. This is imported-record evidence, not guaranteed complete calendar coverage.",
        "es": "Las entradas cubren el GP seleccionado y todos los GP anteriores del gráfico: un grupo de nombre exacto para puntos acumulados, o todos los pilotos con nombre usados para calcular posiciones (no solo los N primeros del gráfico). Los grupos SQL de GP/fecha/nombre/UUID con puntos completos determinan las filas; los grupos incompletos siguen excluidos, no son ceros. El gráfico existente rellena grupos ausentes con cero. Se conservan las identidades RAC/SPR y de sesiones reiniciadas; la clasificación oficial es independiente. Son registros importados, no una garantía de cobertura completa.",
        "it": "Gli input coprono il GP selezionato e tutti i GP precedenti del grafico: un gruppo di nome esatto per i punti cumulativi, oppure tutti i piloti con nome usati nel calcolo delle posizioni (non solo i primi N del grafico). I gruppi SQL GP/data/nome/UUID con punti completi determinano le righe; i gruppi incompleti restano esclusi, non sono zeri. Il grafico esistente riempie i gruppi assenti con zero. Le identità RAC/SPR e delle sessioni riavviate restano separate; la classifica ufficiale è indipendente. Sono record importati, non una garanzia di copertura completa.",
    },
    "championship_evidence_mismatch": {"en": "Source classifications do not match the displayed cumulative championship points. Refresh before selecting evidence.", "es": "Los resultados de origen no coinciden con los puntos acumulados mostrados. Actualiza antes de seleccionar registros.", "it": "I risultati sorgente non corrispondono ai punti cumulativi mostrati. Aggiorna prima di selezionare i record."},
    "championship_source_no_complete_groups": {"en": "No complete imported point groups exist in this GP prefix for the selected scope. The chart's filled zero is not proof of a complete scoring archive.", "es": "No hay grupos de puntos importados completos hasta este GP para el ámbito seleccionado. El cero del gráfico no demuestra un archivo de puntuaciones completo.", "it": "Non esistono gruppi di punti importati completi fino a questo GP per l'ambito selezionato. Lo zero del grafico non dimostra un archivio completo dei punteggi."},
    "team_evidence_mismatch": {"en": "Source classifications do not match the displayed team total. Refresh before selecting evidence.", "es": "Los resultados de origen no coinciden con el total del equipo. Actualiza antes de seleccionar registros.", "it": "I risultati sorgente non corrispondono al totale della squadra. Aggiorna prima di selezionare i record."},
    "constructor_evidence_mismatch": {"en": "Source classifications do not match the displayed constructor aggregate. Refresh before selecting evidence.", "es": "Los resultados de origen no coinciden con el agregado del constructor. Actualiza antes de seleccionar registros.", "it": "I risultati sorgente non corrispondono all'aggregato del costruttore. Aggiorna prima di selezionare i record."},
    "classic_efficiency_evidence_method": {"en": "Official standings points are separate from the classification points used for efficiency. The nominal maximum counts recorded RAC/SPR entries, not the full calendar. SQL season/name groups with complete points supply these inputs; excluded incomplete groups are not shown. Every contributing rider UUID is disclosed, even when a name group differs from the official rider ID. Legacy is_final is this chart's existing availability gate, not proof of reviewed season finality; unavailable percentages remain unavailable.", "es": "Los puntos oficiales son distintos de los puntos de resultados usados para la eficiencia. El máximo nominal cuenta registros RAC/SPR, no todo el calendario. Los grupos SQL de temporada/nombre con puntos completos aportan estos datos; no se muestran grupos incompletos excluidos. Se indican todos los UUID, aunque el grupo difiera del piloto oficial. is_final es el filtro de disponibilidad existente, no prueba de finalización revisada; los porcentajes no disponibles siguen así.", "it": "I punti ufficiali sono distinti dai punti dei risultati usati per l'efficienza. Il massimo nominale conta record RAC/SPR, non l'intero calendario. I gruppi SQL stagione/nome con punti completi forniscono questi dati; i gruppi incompleti esclusi non sono mostrati. Tutti gli UUID sono indicati, anche se il gruppo differisce dal pilota ufficiale. is_final è il filtro di disponibilità esistente, non prova di finalità verificata; le percentuali non disponibili restano tali."},
    "efficiency_evidence_mismatch": {"en": "Source inputs do not match the displayed points-efficiency calculation. Refresh before selecting evidence.", "es": "Los datos de origen no coinciden con el cálculo de eficiencia mostrado. Actualiza antes de seleccionar registros.", "it": "I dati sorgente non corrispondono al calcolo di efficienza visualizzato. Aggiorna prima di selezionare i record."},
    "classic_profile_evidence_method": {"en": "These are the currently filtered Classic profile rows, without a scoring or finished-session gate. Podiums include wins; missing points remain missing.", "es": "Son las filas del perfil Classic con los filtros actuales, sin exigir puntos ni sesiones finalizadas. Los podios incluyen victorias; los puntos ausentes siguen ausentes.", "it": "Sono le righe del profilo Classic con i filtri attuali, senza richiedere punti o sessioni concluse. I podi includono le vittorie; i punti mancanti restano mancanti."},
    "source_session_not_navigable": {"en": "This source session is not marked finished; its evidence remains visible but race navigation is unavailable.", "es": "Esta sesión de origen no figura como finalizada; sus registros siguen visibles, pero no se puede abrir la carrera.", "it": "Questa sessione sorgente non risulta conclusa; i record restano visibili, ma la navigazione alla gara non è disponibile."},
    "source_event_id": {"en": "Event ID", "es": "ID del evento", "it": "ID evento"},
    "select_source_lap": {"en": "Select an exact recorded lap", "es": "Selecciona una vuelta registrada exacta", "it": "Seleziona un giro registrato esatto"},
    "top_source_group": {"en": "Select a rider-name season group", "es": "Selecciona un grupo de nombre y temporada", "it": "Seleziona un gruppo nome-stagione"},
    "pilot_source_group": {"en": "Inspect a ranking name/nationality group", "es": "Examinar un grupo de nombre/nacionalidad", "it": "Esamina un gruppo nome/nazionalità"},
    "pilot_title_source": {"en": "Select a stored title record", "es": "Selecciona un registro de título", "it": "Seleziona un record di titolo"},
    "pilot_title_source_method": {
        "en": "These are this ranking's stored is_final=1, position=1 inputs, grouped by SQL name across nationalities. They are separate from classification points; the stored flag is not reviewed-finality evidence.",
        "es": "Son las entradas almacenadas is_final=1, position=1 de este ranking, agrupadas por nombre SQL entre nacionalidades. Son distintas de los puntos de resultados; la marca almacenada no acredita una revisión de finalización.",
        "it": "Sono gli input memorizzati is_final=1, position=1 di questa classifica, raggruppati per nome SQL tra nazionalità. Sono separati dai punti dei risultati; il flag non prova una verifica di finalità.",
    },
    "classic_pilot_ranking_evidence_method": {
        "en": "Complete SQL name/nationality membership includes every classification session type and all raw rider UUIDs. Points use RAC/SPR only; efficiency retains all first-year inputs and the existing recorded-entry nominal maximum. Rates retain every RAC denominator, including DNS and unmapped statuses; qualifying inputs retain all era-eligible Q2 entries. Flags distinguish numerator, point and first-year inputs. Ranking bars identify derived groups, not one classification.",
        "es": "El grupo SQL completo de nombre/nacionalidad incluye todos los tipos de sesión y UUID. Los puntos usan solo RAC/SPR; la eficiencia conserva las entradas del primer año y el máximo nominal existente. Las tasas conservan todo el denominador RAC, incluidos DNS y estados no asignados; las entradas Q2 respetan la era. Las marcas distinguen numeradores, puntos y primer año. Las barras identifican grupos derivados, no un resultado.",
        "it": "Il gruppo SQL completo nome/nazionalità include tutti i tipi di sessione e UUID. I punti usano solo RAC/SPR; l'efficienza conserva gli input del primo anno e il massimo nominale esistente. Le percentuali conservano tutti i denominatori RAC, inclusi DNS e stati non associati; gli input Q2 rispettano l'era. Gli indicatori distinguono numeratori, punti e primo anno. Le barre identificano gruppi derivati, non un risultato.",
    },
    "career_source_mode": {"en": "Source calculation", "es": "Cálculo de origen", "it": "Calcolo di origine"},
    "career_source_annual": {"en": "Selected annual metric", "es": "Métrica anual seleccionada", "it": "Metrica annuale selezionata"},
    "career_source_cumulative": {"en": "Selected cumulative prefix", "es": "Prefijo acumulado seleccionado", "it": "Prefisso cumulativo selezionato"},
    "career_source_records": {"en": "Records to inspect", "es": "Registros a examinar", "it": "Record da esaminare"},
    "career_records_metric": {"en": "Selected metric inputs", "es": "Entradas de la métrica seleccionada", "it": "Input della metrica selezionata"},
    "career_records_membership": {"en": "Complete SQL membership (metric_input marks contributors)", "es": "Grupo SQL completo (metric_input marca contribuyentes)", "it": "Appartenenza SQL completa (metric_input indica contributori)"},
    "classic_sector_delta_evidence_method": {
        "en": "Keyboard evidence for a derived heatmap cell: all parsed, non-missing samples of this sector across the loaded rider-name cohort, including the delta baseline. Selected-name and global minimum flags preserve every tied input. Zero sectors remain eligible; no sector positivity filter or new pace cleaning is applied. A heatmap minimum/delta is not one raw lap identity.",
        "es": "Evidencia por teclado de una celda derivada: todas las muestras interpretadas no ausentes del sector en el grupo cargado, incluida la referencia del delta. Marcas de mínimos del nombre seleccionado y global conservan empates. Ceros siguen elegibles; no se aplica filtro positivo ni nueva limpieza. Un mínimo/delta no es una sola vuelta.",
        "it": "Evidenza da tastiera di una cella derivata: tutti i campioni interpretati non mancanti del settore nel gruppo caricato, inclusa la base delta. Indicatori dei minimi del nome selezionato e globale conservano i pari merito. Zeri restano ammissibili; nessun filtro positivo o nuova pulizia. Un minimo/delta non è un singolo giro.",
    },
    "sector_min_source_rider": {"en": "Inspect rider-name minima", "es": "Examinar mínimos del nombre del piloto", "it": "Esamina minimi del nome pilota"},
    "speed_max_source_rider": {"en": "Inspect rider-name maximum speed", "es": "Examinar velocidad máxima del nombre del piloto", "it": "Esamina velocità massima del nome pilota"},
    "classic_speed_maximum_evidence_method": {
        "en": "Complete raw positive-speed inputs for this maximum-speed name group, not pace-cleaned laps. Maximum flags retain every tie; when context is shown, parent_context_input retains the original first idxmax row. Pit laps and missing/invalid lap times are still eligible. A maximum bar identifies a derived name group, not one raw lap.",
        "es": "Entradas completas de velocidad positiva sin limpieza de ritmo para este nombre. Marcas de máximo conservan empates; parent_context_input conserva el primer idxmax cuando se muestra contexto. Vueltas en boxes y tiempos ausentes/inválidos siguen elegibles. La barra identifica un grupo derivado, no una vuelta.",
        "it": "Input completi di velocità positiva senza pulizia ritmo per questo nome. Indicatori di massimo conservano pari merito; parent_context_input conserva il primo idxmax quando il contesto è mostrato. Giri ai box e tempi mancanti/non validi restano ammissibili. La barra identifica un gruppo derivato, non un giro.",
    },
    "classic_speed_sample_evidence_method": {
        "en": "All raw positive-speed samples used by the selected rider-name distribution and observed trend. Exact trend dots identify session/rider/lap records; derived box statistics do not. No pit, pace, or lap-time validity filter is added, and missing/zero/negative speed exclusions remain unchanged.",
        "es": "Todas las muestras de velocidad positiva usadas por la distribución y tendencia. Puntos observados identifican sesión/piloto/vuelta; estadísticas de caja no. No se añaden filtros de boxes, ritmo o validez del tiempo; exclusiones de velocidad ausente/cero/negativa no cambian.",
        "it": "Tutti i campioni di velocità positiva usati da distribuzione e andamento. Punti osservati identificano sessione/pilota/giro; statistiche box no. Nessun filtro box, ritmo o validità tempo aggiunto; esclusioni di velocità mancante/zero/negativa restano invariate.",
    },
    "classic_tyre_score_evidence_method": {
        "en": "Complete rider/GP score groups for the selected season score or GP advantage, including field comparators that are absent from the season ranking. Original GP/name grouping, first/last-third order, per-GP rounding and field averages remain unchanged. Heatmap cells use the keyboard GP selector; derived advantages are not raw lap identities.",
        "es": "Grupos completos piloto/GP del puntaje seleccionado, incluidos comparadores ausentes del ranking anual. Agrupación GP/nombre, orden de tercios, redondeo y medias no cambian. Celdas del mapa usan selector GP por teclado; ventajas derivadas no son vueltas.",
        "it": "Gruppi completi pilota/GP del punteggio selezionato, inclusi comparatori assenti dalla classifica annuale. Gruppi GP/nome, ordine terzi, arrotondamento e medie non cambiano. Celle della mappa usano selettore GP da tastiera; vantaggi derivati non sono giri.",
    },
    "tyre_score_all_gps": {"en": "All contributing Grands Prix", "es": "Todos los Grandes Premios contribuyentes", "it": "Tutti i Gran Premi contribuenti"},
    "classic_tyre_score_lap_evidence_method": {
        "en": "Complete SQL non-pit RAC records for the selected GPs, including median-cutoff inputs and short groups excluded from scoring. Flags distinguish parsed median inputs, six-lap eligibility, retained scoring rows and exact first/last-third members. The original strict 1.10× GP/name median cutoff is retained, not the pace cleaner. Recorded pace trends do not prove tyre age, replacement or condition.",
        "es": "Registros SQL RAC sin boxes completos para los GP seleccionados, incluidos medianas y grupos cortos excluidos. Marcas distinguen medianas, elegibilidad de seis vueltas, filas de puntaje y tercios exactos. Se conserva corte estricto 1,10× mediana GP/nombre, no limpieza de ritmo. Ritmo no prueba edad, cambio o estado del neumático.",
        "it": "Record SQL RAC non-box completi per i GP selezionati, inclusi mediane e gruppi corti esclusi. Indicatori distinguono mediane, ammissibilità sei giri, righe punteggio e terzi esatti. Taglio stretto 1,10× mediana GP/nome conservato, non pulizia ritmo. Passo non prova età, cambio o stato pneumatico.",
    },
    "classic_sector_ideal_evidence_method": {
        "en": "Complete cleaned inputs for this rider-name Best/Ideal comparison. Best and each sector's minimum flag preserve ties and their exact recorded laps; an ideal lap may combine different laps and is never assigned one fabricated lap identity. All four sector minima are still required for Ideal, and raw missing/invalid sector text is retained.",
        "es": "Entradas limpias completas del nombre para Mejor/Ideal. Marcas de mejor vuelta y mínimos conservan empates y vueltas exactas; una ideal puede combinar vueltas distintas y no recibe identidad inventada. Se requieren cuatro mínimos; se conserva texto ausente/inválido.",
        "it": "Input puliti completi del nome per Migliore/Ideale. Indicatori del miglior giro e minimi conservano pari merito e giri esatti; un ideale può combinare giri diversi e non riceve identità inventata. Servono quattro minimi; testo mancante/non valido resta conservato.",
    },
    "classic_career_comparison_evidence_method": {
        "en": "Exact SQL name/season groups from the selected career comparison. Full RAC/SPR/Q membership and UUIDs are checked before selecting metric inputs. Points/efficiency retain all RAC/SPR entries; Q scores never contribute. Wins/podiums select matching RAC rows, win rate retains every RAC denominator entry, and poles retain era-eligible Q2 inputs. Cumulative points retain the original missing-total propagation and complete name-group prefix; no missing or Q-only season is skipped. Counts/calculations must match the parent report.",
        "es": "Grupos SQL exactos de nombre/temporada de la comparación seleccionada. Se comprueban registros RAC/SPR/Q y UUID antes de seleccionar entradas. Puntos/eficiencia conservan todos los RAC/SPR; los puntos Q no contribuyen. Victorias/podios seleccionan RAC coincidentes; el porcentaje de victorias conserva todos los RAC; poles conserva Q2 elegibles. Puntos acumulados conserva totales ausentes y el prefijo completo; no omite temporadas ausentes ni de solo Q. Conteos/cálculos deben coincidir con el informe.",
        "it": "Esatti gruppi SQL nome/stagione del confronto selezionato. Appartenenza RAC/SPR/Q e UUID sono verificati prima di selezionare gli input. Punti/efficienza conservano tutti i RAC/SPR; i punti Q non contribuiscono. Vittorie/podi selezionano RAC corrispondenti; il tasso vittorie conserva tutti i RAC; pole conserva Q2 ammissibili. Punti cumulativi conserva totali mancanti e prefisso completo; nessuna stagione mancante o solo Q viene saltata. Conteggi/calcoli devono coincidere col report.",
    },
    "classic_top_rider_evidence_method": {
        "en": "Exact SQL season/rider-name RAC/SPR groups used by Top Riders Evolution. All rider UUIDs are disclosed without name normalization. Efficiency retains every recorded entry, including DNS, zero, negative and missing scores; any missing race/Sprint score keeps the existing grouped total missing. Its nominal maximum counts recorded entries, not the full calendar. Wins/podiums use only matching RAC classifications; helper counts and totals must match the parent SQL group.",
        "es": "Grupos SQL exactos de temporada/nombre RAC/SPR usados por la evolución de pilotos. Se muestran todos los UUID sin normalizar nombres. La eficiencia conserva cada registro, incluidos DNS, ceros, negativos y puntos ausentes; cualquier puntuación ausente mantiene el total del grupo ausente. El máximo nominal cuenta registros, no el calendario completo. Victorias/podios usan resultados RAC coincidentes; conteos y totales deben coincidir con SQL.",
        "it": "Esatti gruppi SQL stagione/nome RAC/SPR usati dall'evoluzione piloti. Tutti gli UUID sono mostrati senza normalizzare nomi. L'efficienza conserva ogni record, inclusi DNS, zeri, negativi e punti mancanti; qualsiasi punteggio mancante mantiene mancante il totale del gruppo. Il massimo nominale conta record, non tutto il calendario. Vittorie/podi usano classifiche RAC corrispondenti; conteggi e totali devono coincidere con SQL.",
    },
    "timing_source_point": {"en": "Select a derived timing comparison", "es": "Selecciona una comparación de tiempos derivada", "it": "Seleziona un confronto temporale derivato"},
    "position_eligibility_page": {"en": "Classification eligibility inputs page", "es": "Página de entradas de elegibilidad", "it": "Pagina degli input di ammissibilità"},
    "classic_gap_evidence_method": {
        "en": "A gap point is derived from cumulative timing, not one raw lap. Inputs include every selected rider-name group's recorded laps through this lap, including pit/slow laps and invalid timing rows. The existing contiguous-positive-timing and all-riders-available rules remain unchanged. Raw lap choices identify individual inputs, not the derived gap.",
        "es": "Un punto de diferencia se deriva del tiempo acumulado, no de una vuelta individual. Las entradas incluyen vueltas registradas de todos los grupos seleccionados hasta esta vuelta, incluidas paradas, vueltas lentas y tiempos inválidos. No cambian las reglas de tiempos positivos contiguos y disponibilidad de todos los pilotos. Las vueltas seleccionables son entradas, no la diferencia derivada.",
        "it": "Un punto di distacco deriva dai tempi cumulativi, non da un singolo giro. Gli input includono i giri registrati di tutti i gruppi selezionati fino a questo giro, inclusi pit, giri lenti e tempi invalidi. Le regole di tempi positivi contigui e disponibilità di tutti restano invariate. I giri selezionabili sono input, non il distacco derivato.",
    },
    "classic_position_evidence_method": {
        "en": "A rank point is an elapsed-time comparison, not an observed position or one raw lap. All classification rows establish the existing total-laps eligibility set; all loaded rider-name timing prefixes supply the comparison, including riders outside the plotted subset. No rank calculation or source grouping is changed.",
        "es": "Un punto de posición compara tiempos acumulados; no es una posición observada ni una vuelta individual. Todas las clasificaciones determinan el conjunto existente según vueltas totales; los tiempos acumulados de todos los grupos cargados aportan la comparación, incluidos los no dibujados. No cambian el cálculo ni los grupos.",
        "it": "Un punto di posizione confronta tempi cumulativi; non è una posizione osservata o un singolo giro. Tutte le classifiche determinano l'insieme esistente in base ai giri totali; tutti i prefissi temporali caricati forniscono il confronto, inclusi i gruppi non tracciati. Calcolo e raggruppamento restano invariati.",
    },
    "classic_position_prefix_inputs": {
        "en": "Complete recorded timing inputs through the selected comparison lap, without pace-cleaning or plotted-rider filtering. Pit/slow/invalid rows remain raw. The keyboard chooser opens an individual input record, never a fabricated raw identity for the derived rank.",
        "es": "Entradas de tiempos registradas completas hasta la vuelta comparada, sin el filtro de ritmo ni de pilotos dibujados. Se conservan paradas, vueltas lentas y registros inválidos. El selector abre una entrada individual, nunca una identidad original inventada para la posición derivada.",
        "it": "Input temporali registrati completi fino al giro confrontato, senza il filtro di passo o dei piloti tracciati. Pit, giri lenti e record invalidi restano originali. Il selettore apre un singolo input, mai un'identità originale inventata per la posizione derivata.",
    },
    "classic_degradation_evidence_method": {
        "en": "Exact selected cleaned laps after lap one with a known plotting order, supplied to the dots and each label's LOWESS fit. Plotting order counts selected samples within the existing rider-name/run-number groups; it does not establish tyre age or replacements. Dots identify raw session/rider/lap records. Fitted-curve coordinates are derived; use the keyboard chooser for their input samples. Recorded tyre labels remain raw, including missing labels.",
        "es": "Vueltas filtradas seleccionadas posteriores a la primera con orden de trazado conocido, usadas por los puntos y el ajuste LOWESS de cada etiqueta. El orden cuenta muestras seleccionadas por nombre/número de tanda; no determina edad ni cambios de neumáticos. Los puntos identifican sesión/piloto/vuelta. Las coordenadas ajustadas son derivadas; sus entradas se seleccionan con el control de teclado. Se conservan etiquetas originales, incluidas las ausentes.",
        "it": "Esatti giri filtrati selezionati dopo il primo con ordine di tracciamento noto, usati dai punti e dal fit LOWESS di ogni etichetta. L'ordine conta campioni selezionati per nome/numero di run; non dimostra età o sostituzioni delle gomme. I punti identificano sessione/pilota/giro. Le coordinate del fit sono derivate; gli input si scelgono con il controllo da tastiera. Etichette originali conservate, incluse quelle mancanti.",
    },
    "classic_distribution_evidence_method": {
        "en": "Exact cleaned laps for the selected rider-name groups, shared by the distribution and consistency statistics. Cleaning uses the complete session before rider selection. Violin/box dots identify recorded laps; ridge density coordinates are derived, so use the keyboard chooser for its raw inputs. Raw timing/sector fields, UUIDs and tyre labels are preserved without changing name grouping.",
        "es": "Vueltas filtradas exactas de los grupos de nombres seleccionados, compartidas por la distribución y las estadísticas. El filtro usa toda la sesión antes de seleccionar pilotos. Los puntos de violín/caja identifican vueltas; las coordenadas de densidad son derivadas, por lo que sus entradas se seleccionan con el control de teclado. Se conservan campos originales, UUID y etiquetas de neumáticos sin cambiar los grupos.",
        "it": "Esatti giri filtrati dei gruppi di nomi selezionati, condivisi da distribuzione e statistiche. Il filtro usa l'intera sessione prima della selezione. I punti di violino/box identificano giri; le coordinate di densità sono derivate, quindi gli input si selezionano con il controllo da tastiera. Campi originali, UUID ed etichette gomme restano invariati.",
    },
    "classic_distribution_sector_evidence_method": {
        "en": "{sector} points use the same selected cleaned laps with a recorded parsed sector value. Missing sector values are excluded; zero or other parsed values are retained by this existing cohort. Each dot identifies its exact session/rider/lap row, not an ideal lap or tyre-condition measurement.",
        "es": "Los puntos de {sector} usan las mismas vueltas filtradas con un valor de sector interpretado. Se excluyen los valores ausentes; los ceros y otros valores interpretados se conservan según el grupo existente. Cada punto identifica sesión/piloto/vuelta exactos, no una vuelta ideal ni el estado del neumático.",
        "it": "I punti {sector} usano gli stessi giri filtrati con un valore settore interpretato. Valori mancanti esclusi; zeri e altri valori interpretati restano nel gruppo esistente. Ogni punto identifica l'esatta sessione/pilota/giro, non un giro ideale o lo stato delle gomme.",
    },
    "rhythm_source_mean": {"en": "Selected rider-name mean inputs", "es": "Entradas de la media del nombre seleccionado", "it": "Input della media del nome selezionato"},
    "rhythm_source_delta": {"en": "All mean inputs used for the delta baseline", "es": "Todas las medias usadas para la referencia del delta", "it": "Tutti gli input delle medie usati per la base del delta"},
    "classic_rhythm_source_value": {
        "en": "{rider}: {count} recorded best laps; mean {mean}; lowest group mean {baseline}; delta {delta} s.",
        "es": "{rider}: {count} mejores vueltas registradas; media {mean}; menor media de grupo {baseline}; delta {delta} s.",
        "it": "{rider}: {count} migliori giri registrati; media {mean}; media minima di gruppo {baseline}; delta {delta} s.",
    },
    "classic_rhythm_evidence_method": {
        "en": "Exact best-N cleaned laps used by the existing rider-name mean. Equal-time ties retain input order; groups with fewer than N samples average only their recorded samples, not padded zeroes. Delta evidence includes every group's best-N inputs because the lowest mean is chosen across all groups. Session/rider/lap identities and raw fields remain visible; no UUID regrouping or tyre-condition inference.",
        "es": "Mejores N vueltas filtradas exactas usadas por la media existente por nombre. Los empates conservan el orden de entrada; los grupos con menos de N muestras promedian solo las registradas, sin ceros añadidos. El delta incluye las entradas de todos los grupos porque la menor media se elige entre todos. Se conservan identidades y campos originales, sin reagrupar por UUID ni inferir el estado de neumáticos.",
        "it": "Esatti migliori N giri filtrati usati dalla media esistente per nome. I tempi uguali mantengono l'ordine di input; gruppi con meno di N campioni usano solo quelli registrati, senza zeri aggiunti. Il delta include gli input di tutti i gruppi perché la media minima è scelta fra tutti. Identità e campi originali restano visibili, senza raggruppare per UUID o inferire lo stato delle gomme.",
    },
    "classic_lap_evidence_method": {
        "en": "Exact cleaned lap samples for the selected rider-name groups. Cleaning uses the complete session's finite positive non-pit times and a strict session-median × 115% cutoff before rider selection. Session, rider UUID and lap number identify each recorded row; raw timing, sectors and tyre labels are shown without a tyre-condition claim.",
        "es": "Muestras exactas de vueltas filtradas de los grupos de nombres seleccionados. El filtro usa los tiempos positivos finitos sin parada de toda la sesión y un límite estricto de mediana de sesión × 115%, antes de seleccionar pilotos. Sesión, UUID y vuelta identifican cada registro; se muestran tiempos, sectores y etiquetas de neumáticos sin afirmar su estado.",
        "it": "Campioni esatti di giri filtrati dei gruppi di nomi selezionati. Il filtro usa i tempi positivi finiti senza pit dell'intera sessione e una soglia stretta di mediana di sessione × 115%, prima della selezione dei piloti. Sessione, UUID e giro identificano ogni record; tempi, settori ed etichette gomme non attestano lo stato delle gomme.",
    },
    "source_session_id": {"en": "Session ID", "es": "ID de la sesión", "it": "ID sessione"},
    "source_rider_id": {"en": "Rider ID", "es": "ID del piloto", "it": "ID pilota"},
    "source_circuit_key": {"en": "Physical circuit key", "es": "Clave del circuito físico", "it": "Chiave del circuito fisico"},
    "source_display_group": {"en": "Chart display-name group (optional)", "es": "Grupo por nombre del gráfico (opcional)", "it": "Gruppo per nome del grafico (facoltativo)"},
    "source_group_identity_count": {"en": "This display-name group contains {count} recorded rider identities; each source row retains its ID.", "es": "Este grupo contiene {count} identidades de piloto registradas; cada fila conserva su ID.", "it": "Questo gruppo contiene {count} identità pilota registrate; ogni riga mantiene il suo ID."},
    "circuit_evidence_method": {"en": "Exact recorded race classifications behind the current circuit wins/podium counts. Existing display-name grouping is retained, without a scoring or finished-session gate; this is not timing evidence.", "es": "Clasificaciones de carrera exactas que sustentan las victorias y podios del circuito actual. Se mantiene la agrupación por nombre, sin exigir puntos ni sesiones finalizadas; no son registros de cronometraje.", "it": "Classifiche di gara esatte alla base delle vittorie e dei podi del circuito attuale. Si mantiene il raggruppamento per nome, senza richiedere punti o sessioni concluse; non sono prove di cronometraggio."},
    "navigation_native_theme": {"en": "Classic keeps its browser theme; this link's Paddock theme is not applied.", "es": "Classic mantiene su tema del navegador; no aplica el tema de Paddock del enlace.", "it": "Classic mantiene il tema del browser; il tema Paddock del link non viene applicato."},
    "paddock_link": {"en": "Open Paddock App", "es": "Abrir la app Paddock", "it": "Apri l'app Paddock"},
    "paddock_link_help": {"en": "Explore the new React dashboard (currently in English). Opens in a new tab.", "es": "Explora el nuevo panel React (actualmente en inglés). Se abre en otra pestaña.", "it": "Esplora la nuova dashboard React (attualmente in inglese). Si apre in una nuova scheda."},
    "rider_identity_scope": {"en": "{season} · {categories}", "es": "{season} · {categories}", "it": "{season} · {categories}"},
    "rider_all_seasons": {"en": "All seasons", "es": "Todas las temporadas", "it": "Tutte le stagioni"},
    "rider_context_error": {"en": "Cannot load rider identity context: {reason}", "es": "No se puede cargar el contexto del piloto: {reason}", "it": "Impossibile caricare il contesto del pilota: {reason}"},
    "rider_birth_date": {"en": "Born", "es": "Nacimiento", "it": "Data di nascita"},
    "rider_birthplace": {"en": "Birthplace", "es": "Lugar de nacimiento", "it": "Luogo di nascita"},
    "rider_reported_height": {"en": "Reported height: **{height} cm** (source retrieved {date}; not a historical measurement).", "es": "Altura declarada: **{height} cm** (fuente consultada el {date}; no es una medida histórica).", "it": "Altezza dichiarata: **{height} cm** (fonte consultata il {date}; non è una misura storica)."},
    "rider_biography_source": {"en": "Biography source", "es": "Fuente biográfica", "it": "Fonte biografica"},
    "rider_number_artwork": {"en": "Rider number artwork", "es": "Diseños de dorsales", "it": "Grafica dei numeri di gara"},
    "rider_number_source": {"en": "Artwork source", "es": "Fuente del diseño", "it": "Fonte della grafica"},
    "rider_number_reference": {"en": "Number design reference", "es": "Diseño de dorsal de referencia", "it": "Grafica del numero di riferimento"},
    "rider_number_credits": {"en": "Number artwork references", "es": "Referencias de los dorsales", "it": "Riferimenti della grafica dei numeri"},
    "profile_poles": {"en": "Q2 poles", "es": "Poles Q2", "it": "Pole Q2"},
    "profile_poles_events": {"en": "Q2 events", "es": "Q2", "it": "Q2"},
    "comparison_finishes_ahead": {"en": "Finishes ahead", "es": "Llegadas por delante", "it": "Arrivi davanti"},
    "profile_poles_method": {
        "en": "Poles count recorded P1 finishes in completed Q2: MotoGP from 2013; Moto2/Moto3 from 2019. Q2 events count this rider's recorded classified Q2 results, not all race weekends. Blank poles mean unavailable evidence, not zero. These partial-import counts are not complete historical or penalty-adjusted starting-grid pole totals.",
        "es": "Las poles cuentan P1 registradas en Q2 finalizadas: MotoGP desde 2013; Moto2/Moto3 desde 2019. Las Q2 cuentan resultados clasificados registrados de este piloto, no todos los fines de semana. Una pole en blanco indica datos no disponibles, no cero. Estos recuentos parciales no son totales históricos completos ni poles de parrilla ajustadas por sanciones.",
        "it": "Le pole contano P1 registrate in Q2 concluse: MotoGP dal 2013; Moto2/Moto3 dal 2019. Le Q2 contano risultati classificati registrati di questo pilota, non tutti i fine settimana. Le pole vuote indicano dati non disponibili, non zero. Questi conteggi parziali non sono totali storici completi né pole di griglia corrette per penalità.",
    },
    "rider_portrait_credit": {
        "en": "Photo: {creator} / Wikimedia Commons · [Source]({source}) · [CC BY-SA 4.0]({license}). EXIF-corrected, cropped, resized and converted to WebP; adapted image contributions are also CC BY-SA 4.0. No endorsement implied.",
        "es": "Foto: {creator} / Wikimedia Commons · [Fuente]({source}) · [CC BY-SA 4.0]({license}). Orientación EXIF corregida, recorte, cambio de tamaño y conversión a WebP; la imagen adaptada también es CC BY-SA 4.0. No implica patrocinio.",
        "it": "Foto: {creator} / Wikimedia Commons · [Fonte]({source}) · [CC BY-SA 4.0]({license}). Orientamento EXIF corretto, ritaglio, ridimensionamento e conversione WebP; anche l'immagine adattata è CC BY-SA 4.0. Nessuna approvazione implicita.",
    },
    "career_timeline_title": {"en": "Career by season and class", "es": "Trayectoria por temporada y categoría", "it": "Carriera per stagione e categoria"},
    "classic_profile_season_evidence_method": {
        "en": "Race-start inputs are imported RAC classifications; points inputs are all imported RAC/SPR classifications in this exact rider, season and class, including unavailable scores. Stored standings are separate rank evidence, never derived from these rows. Archive coverage is not guaranteed complete.",
        "es": "Las entradas de participaciones son clasificaciones RAC importadas; las entradas de puntos son todas las clasificaciones RAC/SPR importadas de este piloto, temporada y categoría exactos, incluidos los puntos no disponibles. Las clasificaciones almacenadas son pruebas de posición independientes, nunca deducidas de estas filas. No se garantiza que el archivo esté completo.",
        "it": "Gli input delle partecipazioni sono classifiche RAC importate; gli input dei punti sono tutte le classifiche RAC/SPR importate per questo pilota, stagione e categoria esatti, inclusi i punteggi non disponibili. Le classifiche memorizzate sono prove separate delle posizioni, mai ricavate da queste righe. La completezza dell'archivio non è garantita.",
    },
    "career_view_classes": {"en": "Class timeline", "es": "Trayectoria por categoría", "it": "Carriera per categoria"},
    "career_view_positions": {"en": "Stored championship position", "es": "Posición del campeonato almacenada", "it": "Posizione in campionato memorizzata"},
    "career_position_method": {
        "en": "Positions from stored standings marked final at import, for the selected seasons and classes, with P1 at the top. This chart does not establish reviewed final-import confirmation. Each class has its own line; stars mark stored titles. Unavailable ranks remain gaps, never inferred from race points.",
        "es": "Posiciones de clasificaciones almacenadas marcadas como finales al importar, para las temporadas y categorías seleccionadas, con P1 arriba. Este gráfico no acredita una confirmación revisada de importación final. Cada categoría tiene su línea; las estrellas indican títulos almacenados. Las posiciones no disponibles quedan como huecos, nunca deducidas de los puntos de carrera.",
        "it": "Posizioni da classifiche memorizzate contrassegnate come finali all'importazione, per le stagioni e categorie selezionate, con P1 in alto. Questo grafico non attesta una conferma verificata dell'importazione finale. Ogni categoria ha la propria linea; le stelle indicano titoli memorizzati. Le posizioni non disponibili restano vuoti, mai dedotti dai punti delle gare.",
    },
    "career_missing_ranks": {
        "en": "Stored final rank unavailable for: {seasons}. These recorded seasons have no position plotted.",
        "es": "Posición final almacenada no disponible para: {seasons}. Estas temporadas registradas no tienen posición en el gráfico.",
        "it": "Posizione finale memorizzata non disponibile per: {seasons}. Queste stagioni registrate non hanno una posizione nel grafico.",
    },
    "career_timeline_method": {
        "en": "Circles show recorded race entries or a stored standing marked final at import. Counts refer to imported races; P labels and stars show independently stored ranks and titles, never inferred from race points. This chart does not establish reviewed final-import confirmation. Each racing class stays separate.",
        "es": "Los círculos muestran participaciones registradas o una clasificación almacenada marcada como final al importar. Los recuentos son de carreras importadas; las etiquetas P y estrellas indican posiciones y títulos almacenados por separado, nunca deducidos de los puntos de carrera. Este gráfico no acredita una confirmación revisada de importación final. Cada categoría se mantiene separada.",
        "it": "I cerchi mostrano partecipazioni registrate o una classifica memorizzata contrassegnata come finale all'importazione. I conteggi riguardano gare importate; etichette P e stelle indicano posizioni e titoli memorizzati separatamente, mai dedotti dai punti delle gare. Questo grafico non attesta una conferma verificata dell'importazione finale. Ogni categoria resta separata.",
    },
    "career_recorded_season": {"en": "Recorded season", "es": "Temporada registrada", "it": "Stagione registrata"},
    "career_official_rank": {"en": "Official final rank", "es": "Posición final oficial", "it": "Posizione finale ufficiale"},
    "career_official_title": {"en": "Official world title", "es": "Título mundial oficial", "it": "Titolo mondiale ufficiale"},
    "career_detail_season": {"en": "Race-detail season", "es": "Temporada del detalle de carreras", "it": "Stagione del dettaglio gare"},
    "no_classified_finishes": {"en": "No classified finishes for this season.", "es": "No hay resultados clasificados en esta temporada.", "it": "Nessun arrivo classificato per questa stagione."},
    "cross_champions_matrix": {"en": "Champions by year and class", "es": "Campeones por año y categoría", "it": "Campioni per anno e categoria"},
    "champion_year_rows": {"en": "Years as rows (narrow screens)", "es": "Años en filas (pantallas estrechas)", "it": "Anni sulle righe (schermi stretti)"},
    "champions_matrix_method": {
        "en": "Only official final rank-one standings are shown, with actual racing classes kept separate. Select an era and hover for full names; source links are listed below. Blank cells mean no stored official champion, not that no championship took place.",
        "es": "Solo se muestran primeros puestos finales oficiales, separando las categorías reales. Selecciona una época y pasa el cursor para ver los nombres completos; las fuentes están debajo. Una celda vacía indica que no hay campeón oficial almacenado, no que no hubiera campeonato.",
        "it": "Sono mostrati solo primi posti finali ufficiali, separando le categorie effettive. Seleziona un'epoca e passa il puntatore per i nomi completi; le fonti sono sotto. Una cella vuota indica l'assenza di un campione ufficiale memorizzato, non l'assenza del campionato.",
    },
    "cross_constructor_eras": {"en": "Constructor eras", "es": "Épocas de constructores", "it": "Epoche dei costruttori"},
    "constructor_eras_method": {
        "en": "Share of imported race-winner records by decade, separately for each actual class. Unknown constructors remain in the denominator; other constructors are grouped without losing wins. These are recorded victories, not official constructor titles or guaranteed full-calendar totals.",
        "es": "Proporción de registros importados de ganadores por década, separada por categoría real. Los constructores desconocidos permanecen en el denominador; los demás se agrupan sin perder victorias. Son victorias registradas, no títulos oficiales de constructores ni totales garantizados del calendario.",
        "it": "Quota dei vincitori di gara importati per decennio, separata per categoria effettiva. I costruttori sconosciuti restano nel denominatore; gli altri sono raggruppati senza perdere vittorie. Sono vittorie registrate, non titoli ufficiali costruttori né totali garantiti dell'intero calendario.",
    },
    "constructor_eras_top": {"en": "Leading constructors per class", "es": "Constructores principales por categoría", "it": "Costruttori principali per categoria"},
    "constructor_unknown": {"en": "Constructor not recorded", "es": "Constructor no registrado", "it": "Costruttore non registrato"},
    "constructor_other": {"en": "Other constructors", "es": "Otros constructores", "it": "Altri costruttori"},
    "constructor_win_share": {"en": "Imported victory share (%)", "es": "Proporción de victorias importadas (%)", "it": "Quota delle vittorie importate (%)"},
    "decade": {"en": "Decade", "es": "Década", "it": "Decennio"},
    "archive_availability_title": {"en": "Archive availability by year and class", "es": "Disponibilidad del archivo por año y categoría", "it": "Disponibilità dell'archivio per anno e categoria"},
    "archive_availability_method": {
        "en": "Availability means stored rows, not completeness. Standings include final and current snapshots; classifications are race results, while laps and complete four-sector rows include all finished session types. Years with imported finished sessions but no selected records are retained. Empty cells do not prove that no race occurred.",
        "es": "La disponibilidad indica filas almacenadas, no integridad. Las clasificaciones del campeonato incluyen datos finales y actuales; los resultados son de carreras, y las vueltas y registros con cuatro sectores incluyen todo tipo de sesión finalizada. Se conservan años con sesiones finalizadas importadas sin registros del tipo elegido. Una celda vacía no demuestra que no hubiera carrera.",
        "it": "La disponibilità indica righe memorizzate, non completezza. Le classifiche del campionato includono dati finali e attuali; i risultati sono di gara, mentre giri e righe con quattro settori includono tutti i tipi di sessione conclusa. Restano visibili anni con sessioni concluse importate senza record del tipo scelto. Una cella vuota non prova che non si sia corsa una gara.",
    },
    "archive_metric_standings": {"en": "Championship standing rows", "es": "Filas de clasificaciones del campeonato", "it": "Righe di classifiche del campionato"},
    "archive_metric_classifications": {"en": "Race classification rows", "es": "Filas de resultados de carrera", "it": "Righe di risultati di gara"},
    "archive_metric_laps": {"en": "Recorded lap rows", "es": "Filas de vueltas registradas", "it": "Righe di giri registrati"},
    "archive_metric_sectors": {"en": "Complete four-sector rows", "es": "Filas con cuatro sectores completos", "it": "Righe con quattro settori completi"},
    "archive_no_rows": {"en": "No stored rows", "es": "Sin filas almacenadas", "it": "Nessuna riga memorizzata"},
    "archive_rows_stored": {"en": "Rows stored", "es": "Filas almacenadas", "it": "Righe memorizzate"},
    "recorded_efficiency_method": {
        "en": "Points efficiency uses only complete recorded race/Sprint entry scores: nominal 25 per race from 1993 and 12 per Sprint from 2023, including recorded DNS entries. It is not calendar-wide championship efficiency; shortened-race maxima are not inferred. Earlier scoring rules, missing scores and unsupported totals remain unavailable.",
        "es": "La eficiencia usa solo puntuaciones completas de las participaciones registradas: máximo nominal de 25 por carrera desde 1993 y 12 por Sprint desde 2023, incluidas las no salidas registradas. No mide todo el calendario ni deduce máximos de carreras acortadas. Las reglas anteriores, puntuaciones ausentes y totales no compatibles quedan sin valor.",
        "it": "L'efficienza usa solo punteggi completi delle partecipazioni registrate: massimo nominale di 25 per gara dal 1993 e 12 per Sprint dal 2023, incluse le mancate partenze registrate. Non misura l'intero calendario e non deduce massimi per gare accorciate. Regole precedenti, punteggi mancanti e totali non supportati restano indisponibili.",
    },
    "no_recorded_points": {
        "en": "No complete recorded point totals are available for this selection.",
        "es": "No hay totales de puntos registrados completos para esta selección.",
        "it": "Nessun totale punti registrato completo per questa selezione.",
    },
    "qualifying_proxy_method": {
        "en": "Qualifying-order proxy, not the actual starting grid: Q2 followed by non-promoted Q1 riders. Supported formats: MotoGP from 2013, Moto2/Moto3 from 2019. Only complete recorded qualifying orders covering every recorded starter are used. DNS excluded; retirees and unclassified starters stay in conversion denominators. Grid penalties are not inferred.",
        "es": "Orden de clasificación aproximado, no parrilla real: Q2 seguida de los pilotos de Q1 no promovidos. Formatos: MotoGP desde 2013, Moto2/Moto3 desde 2019. Solo se usan órdenes completos que cubren a todos los participantes registrados. Se excluyen no salidos; abandonos y no clasificados permanecen en los denominadores. No se deducen sanciones.",
        "it": "Ordine di qualifica indicativo, non griglia effettiva: Q2 seguita dai non promossi della Q1. Formati: MotoGP dal 2013, Moto2/Moto3 dal 2019. Solo ordini completi per tutti i partenti registrati. Esclusi i non partiti; ritirati e non classificati restano nei denominatori. Non si deducono penalità in griglia.",
    },
    "qualifying_proxy_unavailable": {
        "en": "No complete supported qualifying-order and race pairing is available for this selection.",
        "es": "No hay una combinación completa compatible de clasificación y carrera para esta selección.",
        "it": "Nessun abbinamento completo supportato tra qualifica e gara per questa selezione.",
    },
    "classified_gain_method": {
        "en": "Position gains use classified finishes only (minimum five per rider); they are not finish probabilities. Retirements have no invented finishing position.",
        "es": "Las posiciones ganadas usan solo resultados clasificados (mínimo cinco por piloto); no son probabilidades. No se inventan posiciones para abandonos.",
        "it": "I guadagni di posizione usano solo arrivi classificati (minimo cinque per pilota); non sono probabilità. Nessuna posizione viene inventata per i ritirati.",
    },
    "circuit_recorded_pace_method": {
        "en": "Race winner's fastest recorded non-pit lap or classification best lap, by physical circuit, not GP code. Points are observations, not a continuous layout-normalized trend: track layouts, conditions and timing coverage can differ. These are recorded times, not certified valid-lap records.",
        "es": "Mejor vuelta registrada del ganador, sin boxes, o mejor vuelta de clasificación, por circuito físico y no código de GP. Son observaciones, no una tendencia normalizada: trazados, condiciones y cobertura pueden cambiar. No son récords oficiales de vueltas válidas.",
        "it": "Giro registrato più veloce del vincitore, senza box, o miglior giro della classifica, per circuito fisico e non codice GP. Sono osservazioni, non una tendenza normalizzata: tracciati, condizioni e copertura possono cambiare. Non sono record ufficiali di giri validi.",
    },
    "timing_validity_diagnostic": {
        "en": "Timing validity: cancellation flags are not yet stored. Recorded lap and sector comparisons can include cancelled times; they are not official valid-lap rankings.",
        "es": "Validez de tiempos: aún no se guardan las anulaciones. Las comparaciones de vueltas y sectores pueden incluir tiempos anulados; no son clasificaciones oficiales de vueltas válidas.",
        "it": "Validità tempi: le cancellazioni non sono ancora memorizzate. I confronti di giri e settori possono includere tempi cancellati; non sono classifiche ufficiali di giri validi.",
    },
    "circuit_distance": {"en": "Track length", "es": "Longitud del circuito", "it": "Lunghezza del circuito"},
    "circuit_turns": {"en": "Corners", "es": "Curvas", "it": "Curve"},
    "circuit_record_attendance": {"en": "Record MotoGP attendance", "es": "Récord de asistencia de MotoGP", "it": "Record di affluenza MotoGP"},
    "circuit_not_available": {"en": "Unavailable", "es": "No disponible", "it": "Non disponibile"},
    "circuit_diagram": {"en": "Circuit layout", "es": "Trazado del circuito", "it": "Tracciato del circuito"},
    "circuit_facts_source": {"en": "Circuit facts source", "es": "Fuente de los datos del circuito", "it": "Fonte dei dati del circuito"},
    "circuit_attendance_source": {"en": "Attendance record source", "es": "Fuente del récord de asistencia", "it": "Fonte del record di affluenza"},
    "circuit_outline_source": {"en": "Diagram geometry and attribution", "es": "Geometría y atribución del diagrama", "it": "Geometria e attribuzione del diagramma"},
    "attendance_weekend": {"en": "GP weekend", "es": "fin de semana del GP", "it": "weekend del GP"},
    "attendance_race_day": {"en": "race day", "es": "día de la carrera", "it": "giorno della gara"},
    "circuit_layout_help": {
        "en": "Facts and diagrams describe the sourced modern layout, independently of the racing class. Historical layouts may differ; the diagram is not evidence of the configuration used in every season below.",
        "es": "Los datos y diagramas describen el trazado moderno documentado, independientemente de la categoría. Los trazados históricos pueden diferir; el diagrama no demuestra la configuración utilizada en cada temporada.",
        "it": "Dati e diagrammi descrivono il tracciato moderno documentato, indipendentemente dalla categoria. I tracciati storici possono essere diversi; il diagramma non dimostra la configurazione usata in ogni stagione.",
    },
    "circuit_facts_verified": {
        "en": "Fact snapshot verified {date}; source links are provided for later updates.",
        "es": "Datos verificados el {date}; los enlaces permiten consultar actualizaciones posteriores.",
        "it": "Dati verificati il {date}; i collegamenti permettono di consultare aggiornamenti successivi.",
    },
    "circuit_attendance_scope": {
        "en": "{year} · {scope}. Record as reported by the linked source, not a live all-time ranking.",
        "es": "{year} · {scope}. Récord según la fuente enlazada, no una clasificación histórica actualizada en directo.",
        "it": "{year} · {scope}. Record secondo la fonte collegata, non una classifica storica aggiornata in tempo reale.",
    },
    "circuit_facts_unavailable": {
        "en": "Verified circuit facts are not yet available for this circuit.",
        "es": "Todavía no hay datos verificados para este circuito.",
        "it": "Non sono ancora disponibili dati verificati per questo circuito.",
    },
    "circuit_diagram_unavailable": {
        "en": "A verified, reusable diagram is not yet available for this circuit.",
        "es": "Todavía no hay un diagrama verificado y reutilizable para este circuito.",
        "it": "Non è ancora disponibile un diagramma verificato e riutilizzabile per questo circuito.",
    },
    "circuit_attendance_unavailable": {
        "en": "No explicitly reported MotoGP attendance record has been verified; ordinary attendance is not substituted.",
        "es": "No se ha verificado un récord explícito de asistencia de MotoGP; no se sustituye por una asistencia ordinaria.",
        "it": "Non è stato verificato un record esplicito di affluenza MotoGP; non viene sostituito con un'affluenza ordinaria.",
    },
    "categories": {"en": "Categories", "es": "Categorías", "it": "Categorie"},
    "category_detail": {"en": "Detailed analysis category", "es": "Categoría del análisis detallado", "it": "Categoria dell'analisi dettagliata"},
    "select_category": {"en": "Select at least one category.", "es": "Selecciona al menos una categoría.", "it": "Seleziona almeno una categoria."},
    "category_comparison": {"en": "Imported coverage by category", "es": "Cobertura importada por categoría", "it": "Copertura importata per categoria"},
    "imported_race_sessions": {"en": "Imported race sessions", "es": "Sesiones de carrera importadas", "it": "Sessioni di gara importate"},
    "category_comparison_help": {
        "en": "Selected categories are shown separately, without combining championships or points. The detailed charts below show {category}; use the sidebar to switch the detailed analysis.",
        "es": "Las categorías seleccionadas se muestran por separado, sin combinar campeonatos ni puntos. Los gráficos detallados muestran {category}; cambia el análisis detallado en la barra lateral.",
        "it": "Le categorie selezionate sono mostrate separatamente, senza unire campionati o punti. I grafici dettagliati mostrano {category}; cambia l'analisi dettagliata nella barra laterale.",
    },
    "profile_scope_help": {
        "en": "Career view starts with all imported categories and seasons, independently of other pages. Narrow the rider's categories or season in the sidebar.",
        "es": "La vista de trayectoria comienza con todas las categorías y temporadas importadas, independientemente de otras páginas. Filtra las categorías o la temporada del piloto en la barra lateral.",
        "it": "La vista carriera inizia con tutte le categorie e stagioni importate, indipendentemente dalle altre pagine. Filtra le categorie o la stagione del pilota nella barra laterale.",
    },
    "profile_class_points": {
        "en": "Career counts span the selected classes. Points are shown separately by class and season; there is no combined championship or cross-class points-efficiency score. Counts reflect imported records, not a guaranteed complete career.",
        "es": "Los recuentos de trayectoria abarcan las clases seleccionadas. Los puntos se muestran por clase y temporada; no hay un campeonato combinado ni una eficiencia de puntos entre clases. Los recuentos reflejan registros importados, no una trayectoria necesariamente completa.",
        "it": "I conteggi della carriera includono le classi selezionate. I punti sono mostrati per classe e stagione; non esiste un campionato combinato né un'efficienza dei punti tra classi. I conteggi riflettono record importati, non una carriera necessariamente completa.",
    },
    "appearance_help": {
        "en": "Light / dark mode: open the ⋮ menu at the top right and choose Light or Dark. Your browser keeps the selection when you change language or navigate.",
        "es": "Modo claro / oscuro: abre el menú ⋮ de arriba a la derecha y elige Light (claro) o Dark (oscuro). Tu navegador conserva la selección al cambiar de idioma o navegar.",
        "it": "Modalità chiara / scura: apri il menu ⋮ in alto a destra e scegli Light (chiara) o Dark (scura). Il browser mantiene la selezione quando cambi lingua o navighi.",
    },
    "session_types_explainer": {
        "en": "Counts show imported sessions in the selected category lineage grouped by recorded session type, not races or rider-lap records. FP means free practice; P/PR practice; Q qualifying; WUP warm-up; SPR sprint race; and RAC race. Unrecognized source codes are displayed unchanged. Coverage depends on available sources and import progress.",
        "es": "Los recuentos muestran sesiones importadas de la categoría seleccionada agrupadas por su tipo registrado, no carreras ni registros de piloto y vuelta. FP indica entrenamientos libres; P/PR entrenamientos; Q clasificación; WUP calentamiento; SPR carrera sprint; y RAC carrera. Los códigos desconocidos se muestran sin modificar. La cobertura depende de las fuentes disponibles y del progreso de la importación.",
        "it": "I conteggi mostrano sessioni importate della categoria selezionata raggruppate per tipo registrato, non gare né record di pilota e giro. FP indica prove libere; P/PR prove; Q qualifiche; WUP warm-up; SPR gara sprint; e RAC gara. I codici sconosciuti sono mostrati invariati. La copertura dipende dalle fonti disponibili e dall'avanzamento dell'importazione.",
    },
    "races_coverage_explanation": {
        "en": "Counts show imported GP weekends with a session in the selected category lineage, not individual races or a complete historical calendar. Missing weekends can reflect source availability or an unfinished import; they do not prove that no race took place.",
        "es": "Los recuentos muestran los fines de semana de GP importados con una sesión de la categoría seleccionada, no carreras individuales ni un calendario histórico completo. Las ausencias pueden deberse a las fuentes disponibles o a una importación incompleta; no demuestran que no hubiera carrera.",
        "it": "I conteggi mostrano i weekend di GP importati con una sessione della categoria selezionata, non singole gare né un calendario storico completo. Le assenze possono dipendere dalle fonti disponibili o da un'importazione incompleta; non dimostrano che non si sia disputata una gara.",
    },
    "laps_coverage_explanation": {
        "en": "Bars count imported rider-lap records in the selected category, not laps actually raced. Green means a recorded T1 sector, not necessarily all four sectors. Detailed timing comes from available official PDFs; recent seasons generally have richer archives. Official season-final scores are separate from race classifications, which can include verified external points and corroborated missing rows. The pre-1990 backfill adds no lap/sector records. Missing timing or small counts mean unavailable or not-yet-imported data, not zero laps raced or poorer performance.",
        "es": "Las barras cuentan registros de piloto y vuelta de la categoría seleccionada, no vueltas realmente disputadas. El verde indica T1, no necesariamente los cuatro sectores. Los tiempos proceden de PDF oficiales disponibles; los archivos recientes suelen ser más completos. Los puntos finales oficiales del campeonato son distintos de los resultados de carreras, que pueden incluir puntos externos verificados y filas ausentes corroboradas. La importación anterior a 1990 no añade vueltas ni sectores. Las ausencias indican datos no disponibles o aún no importados, no cero vueltas ni peor rendimiento.",
        "it": "Le barre contano record di pilota e giro della categoria selezionata, non giri realmente disputati. Il verde indica T1, non necessariamente tutti i settori. I tempi provengono dai PDF ufficiali disponibili; gli archivi recenti sono generalmente più ricchi. I punteggi finali ufficiali del campionato sono distinti dai risultati delle gare, che possono includere punti esterni verificati e righe mancanti corroborate. L'importazione precedente al 1990 non aggiunge giri o settori. Le assenze indicano dati non disponibili o non ancora importati, non zero giri né prestazioni peggiori.",
    },
    "pace_single_session": {
        "en": "Absolute pace and sector comparisons use one session only. Pit laps, invalid times, and laps at least 15% slower than the session median are excluded.",
        "es": "Las comparaciones de ritmo y sectores usan una sola sesion. Se excluyen vueltas de boxes, tiempos invalidos y vueltas al menos un 15% mas lentas que la mediana de la sesion.",
        "it": "I confronti di passo e settori usano una sola sessione. Sono esclusi giri ai box, tempi non validi e giri almeno il 15% piu lenti della mediana della sessione.",
    },
    "excluded_categories": {
        "en": "Unsupported source categories (excluded from all category families): {categories}",
        "es": "Categorías de origen no admitidas (excluidas de todas las familias): {categories}",
        "it": "Categorie di origine non supportate (escluse da tutte le famiglie): {categories}",
    },
    "category": {"en": "Category", "es": "Categoría", "it": "Categoria"},
    "category_scope": {
        "en": "Selected lineage: {category}. All results, timing, coverage and points are confined to this family.",
        "es": "Familia seleccionada: {category}. Resultados, tiempos, cobertura y puntos se limitan a esta familia.",
        "it": "Famiglia selezionata: {category}. Risultati, tempi, copertura e punti sono limitati a questa famiglia.",
    },
    "official_classification_gap": {
        "en": "No classification rows are imported for this session. An official classification gap is not evidence that no race took place.",
        "es": "No hay resultados importados para esta sesión. Una laguna en la clasificación oficial no demuestra que no hubiera carrera.",
        "it": "Non sono importati risultati per questa sessione. Una lacuna nella classifica ufficiale non dimostra che non si sia disputata una gara.",
    },
    "external_classification_rows": {
        "en": "Includes external-derived classification rows or external supplements to official rows. Official API gaps may remain; unavailable points and timing are not reconstructed.",
        "es": "Incluye resultados derivados de fuentes externas o suplementos a resultados oficiales. Puede haber lagunas en la API oficial; no se reconstruyen puntos ni tiempos no disponibles.",
        "it": "Include risultati derivati da fonti esterne o integrazioni ai risultati ufficiali. Possono restare lacune nell'API ufficiale; punti e tempi non disponibili non vengono ricostruiti.",
    },
    "classification_sources": {
        "en": "Effective classifications retain official API results and clearly identify external-derived rows/supplements. Official classification gaps can remain even where external results exist. No lower-class lap history is imported yet; timing gaps are unavailable data, not zero laps.",
        "es": "Las clasificaciones conservan resultados de la API oficial e identifican las filas y suplementos externos. Puede haber lagunas oficiales aunque existan resultados externos. Todavía no hay historial de vueltas de categorías inferiores; la falta de tiempos no significa cero vueltas.",
        "it": "Le classifiche conservano i risultati dell'API ufficiale e identificano righe e integrazioni esterne. Possono restare lacune ufficiali anche con risultati esterni. Non è ancora importata una cronologia di giri delle classi inferiori; tempi mancanti non significano zero giri.",
    },
    "classification_source": {"en": "Classification source", "es": "Fuente del resultado", "it": "Fonte del risultato"},
    "point_animation_limits": {
        "en": "Points animation uses known imported race scores from 1990 onward within the selected lineage, not official season-final scores. Pre-1990 partial points are excluded; missing scores are unavailable, not zero.",
        "es": "La animación usa puntos de carreras importadas desde 1990 de la familia seleccionada, no puntos finales oficiales. Se excluyen puntos parciales anteriores a 1990; los puntos ausentes no son cero.",
        "it": "L'animazione usa punti delle gare importate dal 1990 della famiglia selezionata, non punteggi finali ufficiali. Sono esclusi punti parziali precedenti al 1990; punti mancanti non sono zero.",
    },
    "race_timing_limits": {
        "en": "Reconstructed from complete lap timing, including slow and pit laps; not official live positions. Missing timing leaves gaps. Comparisons require complete timing for the selected riders; positions require all riders still racing at that lap.",
        "es": "Reconstruccion con tiempos completos, incluidas vueltas lentas y de boxes; no son posiciones oficiales. Los datos incompletos dejan huecos. Las posiciones requieren datos de todos los pilotos aun en carrera.",
        "it": "Ricostruzione da tempi completi, inclusi giri lenti e ai box; non sono posizioni ufficiali. I dati mancanti lasciano vuoti. Le posizioni richiedono dati di tutti i piloti ancora in gara.",
    },
    "race_timing_only": {
        "en": "Cumulative gaps are available only for Race and Sprint sessions.",
        "es": "Las diferencias acumuladas solo estan disponibles en Carrera y Sprint.",
        "it": "I distacchi cumulativi sono disponibili solo per Gara e Sprint.",
    },
    "incomplete_sectors": {
        "en": "Ideal lap and gap are unavailable when any sector is missing.",
        "es": "La vuelta ideal y la diferencia no estan disponibles si falta algun sector.",
        "it": "Il giro ideale e il distacco non sono disponibili se manca un settore.",
    },
    # --- Navigation / Sidebar ---
    "nav_workspace": {"en": "Explore", "es": "Explorar", "it": "Esplora"},
    "nav_analysis": {"en": "Analysis", "es": "Análisis", "it": "Analisi"},
    "nav_overview": {"en": "Overview", "es": "Resumen", "it": "Panoramica"},
    "nav_race": {"en": "Race Centre", "es": "Centro de carrera", "it": "Centro gara"},
    "nav_riders": {"en": "Riders", "es": "Pilotos", "it": "Piloti"},
    "nav_season": {"en": "Season", "es": "Temporada", "it": "Stagione"},
    "nav_history": {"en": "History", "es": "Historia", "it": "Storia"},
    "app_tagline": {
        "en": "Race weekends, rider insights and championship stories.",
        "es": "Grandes premios, análisis de pilotos e historias del campeonato.",
        "it": "Weekend di gara, analisi dei piloti e storie del campionato.",
    },
    "lang_label": {"en": "Language", "es": "Idioma", "it": "Lingua"},
    "viz_home": {"en": "🏠 Home", "es": "🏠 Inicio", "it": "🏠 Home"},
    "viz_rhythm": {"en": "🎯 Pilot Rhythm", "es": "🎯 Ritmo de piloto", "it": "🎯 Ritmo Pilota"},
    "viz_laptimes": {"en": "🏎 Lap Times", "es": "🏎 Tiempos por vuelta", "it": "🏎 Tempi sul Giro"},
    "viz_position": {"en": "📍 Position Battle", "es": "📍 Batalla de posiciones", "it": "📍 Battaglia Posizioni"},
    "viz_distribution": {"en": "📊 Lap Distribution", "es": "📊 Distribución de vueltas", "it": "📊 Distribuzione Giri"},
    "viz_sectors": {"en": "⏱ Sector Heatmap", "es": "⏱ Mapa de sectores", "it": "⏱ Mappa Settori"},
    "viz_tyredeg": {"en": "🛞 Tyre Degradation", "es": "🛞 Degradación de neumáticos", "it": "🛞 Degrado Gomme"},
    "viz_tyrewhisp": {"en": "🧙 Tyre Whisperers", "es": "🧙 Susurradores de neumáticos", "it": "🧙 Sussurratori di Gomme"},
    "viz_speed": {"en": "⚡ Speed Trap", "es": "⚡ Trampa de velocidad", "it": "⚡ Speed Trap"},
    "viz_classification": {"en": "🏆 Classification", "es": "🏆 Clasificación", "it": "🏆 Classifica"},
    "viz_championship": {"en": "🌍 Championship", "es": "🌍 Campeonato", "it": "🌍 Campionato"},
    "viz_teams": {"en": "🏢 Teams & Constructors", "es": "🏢 Equipos y constructores", "it": "🏢 Team e Costruttori"},
    "viz_reliability": {"en": "🔧 Reliability", "es": "🔧 Fiabilidad", "it": "🔧 Affidabilità"},
    "viz_grid": {"en": "🏁 Grid Advantage", "es": "🏁 Ventaja de parrilla", "it": "🏁 Vantaggio Griglia"},
    "viz_circuits": {"en": "🏟 Circuits", "es": "🏟 Circuitos", "it": "🏟 Circuiti"},
    "viz_rankings": {"en": "🏅 Pilot Rankings", "es": "🏅 Ranking de pilotos", "it": "🏅 Classifica Piloti"},
    "viz_profile": {"en": "👤 Pilot Profile", "es": "👤 Perfil del piloto", "it": "👤 Profilo Pilota"},
    "viz_crossyear": {"en": "📈 Cross-Year", "es": "📈 Multi-Temporada", "it": "📈 Multi-Stagione"},

    # --- Sidebar filters ---
    "season": {"en": "Season", "es": "Temporada", "it": "Stagione"},
    "grand_prix": {"en": "Grand Prix", "es": "Gran Premio", "it": "Gran Premio"},
    "session": {"en": "Session", "es": "Sesión", "it": "Sessione"},
    "all_gp": {"en": "All Grand Prix", "es": "Todos los Grandes Premios", "it": "Tutti i Gran Premi"},
    "riders": {"en": "Riders", "es": "Pilotos", "it": "Piloti"},
    "rider": {"en": "Rider", "es": "Piloto", "it": "Pilota"},

    # --- Common labels ---
    "position": {"en": "Position", "es": "Posición", "it": "Posizione"},
    "points": {"en": "Points", "es": "Puntos", "it": "Punti"},
    "wins": {"en": "Wins", "es": "Victorias", "it": "Vittorie"},
    "podiums": {"en": "Podiums", "es": "Podios", "it": "Podi"},
    "poles": {"en": "Poles", "es": "Poles", "it": "Pole"},
    "laps": {"en": "Laps", "es": "Vueltas", "it": "Giri"},
    "lap": {"en": "Lap", "es": "Vuelta", "it": "Giro"},
    "team": {"en": "Team", "es": "Equipo", "it": "Team"},
    "constructor": {"en": "Constructor", "es": "Constructor", "it": "Costruttore"},
    "year": {"en": "Year", "es": "Año", "it": "Anno"},
    "races": {"en": "Races", "es": "Carreras", "it": "Gare"},
    "sprints": {"en": "Sprints", "es": "Sprints", "it": "Sprint"},
    "time": {"en": "Time", "es": "Tiempo", "it": "Tempo"},
    "speed_kmh": {"en": "Speed (km/h)", "es": "Velocidad (km/h)", "it": "Velocità (km/h)"},
    "top_speed": {"en": "Top Speed", "es": "Velocidad máxima", "it": "Velocità Massima"},
    "gap": {"en": "Gap", "es": "Diferencia", "it": "Distacco"},
    "best_lap": {"en": "Best Lap", "es": "Mejor vuelta", "it": "Miglior Giro"},
    "finish_rate": {"en": "Finish Rate", "es": "Tasa de finalización", "it": "Tasso Completamento"},
    "avg_pos": {"en": "Avg Finish Pos", "es": "Pos. media", "it": "Pos. Media"},
    "nationality": {"en": "Nationality", "es": "Nacionalidad", "it": "Nazionalità"},
    "seasons": {"en": "Seasons", "es": "Temporadas", "it": "Stagioni"},
    "championships": {"en": "Championships", "es": "Campeonatos", "it": "Campionati"},
    "dnf": {"en": "DNF", "es": "DNF", "it": "DNF"},
    "dns": {"en": "DNS", "es": "DNS", "it": "DNS"},
    "finished": {"en": "Finished", "es": "Finalizado", "it": "Finito"},

    # --- Home page ---
    "home_view": {"en": "Overview view", "es": "Vista del resumen", "it": "Vista panoramica"},
    "home_championship": {"en": "World Championship", "es": "Campeonato del Mundo", "it": "Campionato del Mondo"},
    "home_coverage": {"en": "Data coverage", "es": "Cobertura de datos", "it": "Copertura dati"},
    "home_championship_title": {
        "en": "{year} {category} World Championship",
        "es": "Campeonato del Mundo de {category} {year}",
        "it": "Campionato del Mondo {category} {year}",
    },
    "home_championship_through": {
        "en": "Imported results through {gp} · {date}",
        "es": "Resultados importados hasta {gp} · {date}",
        "it": "Risultati importati fino a {gp} · {date}",
    },
    "home_points_behind": {
        "en": "{points} points behind the leader",
        "es": "A {points} puntos del líder",
        "it": "A {points} punti dal leader",
    },
    "home_rounds_imported": {
        "en": "{count} GPs represented in the imported standings.",
        "es": "{count} Grandes Premios representados en la clasificación importada.",
        "it": "{count} GP rappresentati nella classifica importata.",
    },
    "home_championship_method": {
        "en": "Race + Sprint points from imported results. Tied riders share a position; official countback is not applied. Missing GPs can change the standings.",
        "es": "Puntos de carreras y sprints de los resultados importados. Los empatados comparten posición; no se aplica el desempate oficial. Los GP ausentes pueden cambiar la clasificación.",
        "it": "Punti di gare e sprint dai risultati importati. I piloti a pari punti condividono la posizione; non si applica lo spareggio ufficiale. I GP mancanti possono cambiare la classifica.",
    },
    "home_gap_to_leader": {"en": "Gap to leader", "es": "Diferencia con el líder", "it": "Distacco dal leader"},
    "home_title_race": {"en": "The title race · top five", "es": "La lucha por el título · cinco primeros", "it": "La corsa al titolo · primi cinque"},
    "home_explore_championship": {"en": "Explore the championship", "es": "Explorar el campeonato", "it": "Esplora il campionato"},
    "home_loaded_note": {
        "en": "Showing imported data, not a live feed. Downloading an Excel workbook does not update the dashboard database.",
        "es": "Se muestran datos importados, no en directo. Descargar un libro Excel no actualiza la base de datos del panel.",
        "it": "Sono mostrati dati importati, non in diretta. Scaricare un file Excel non aggiorna il database del dashboard.",
    },
    "home_title": {"en": "🏠 Database Overview", "es": "🏠 Resumen de la base de datos", "it": "🏠 Panoramica Database"},
    "home_seasons_range": {"en": "📅 Seasons", "es": "📅 Temporadas", "it": "📅 Stagioni"},
    "home_gp_count": {"en": "🏁 Grand Prix", "es": "🏁 Grandes Premios", "it": "🏁 Gran Premi"},
    "home_sessions_count": {"en": "📋 Sessions", "es": "📋 Sesiones", "it": "📋 Sessioni"},
    "home_riders_count": {"en": "🏍 Riders", "es": "🏍 Pilotos", "it": "🏍 Piloti"},
    "home_laps_count": {"en": "⏱ Lap Entries", "es": "⏱ Registros de vueltas", "it": "⏱ Giri Registrati"},
    "home_circuits_count": {"en": "🏟 Circuits", "es": "🏟 Circuitos", "it": "🏟 Circuiti"},
    "races_per_season": {"en": "Races per Season", "es": "Carreras por temporada", "it": "Gare per Stagione"},
    "laps_per_season": {"en": "Lap Data per Season", "es": "Datos de vueltas por temporada", "it": "Dati Giri per Stagione"},
    "laps_sector_per_season": {"en": "Laps & Sector Data per Season", "es": "Vueltas y datos de sectores por temporada", "it": "Giri e Dati Settore per Stagione"},
    "lap_entries": {"en": "Lap Entries", "es": "Registros de vueltas", "it": "Giri Registrati"},
    "top_riders_wins": {"en": "Top Riders by Race Wins", "es": "Pilotos con más victorias", "it": "Piloti per Vittorie"},
    "constructors_wins": {"en": "Constructors by Race Wins", "es": "Constructores por victorias", "it": "Costruttori per Vittorie"},
    "countries_visited": {"en": "Countries Visited", "es": "Países visitados", "it": "Paesi Visitati"},
    "sessions_by_type": {"en": "Sessions by Type", "es": "Sesiones por tipo", "it": "Sessioni per Tipo"},
    "data_source": {
        "en": "Sources: official MotoGP API, official standings archives and timing PDFs; external-derived classification rows/supplements are identified separately. Coverage varies by selected category and import progress.",
        "es": "Fuentes: API MotoGP, archivos oficiales del campeonato y PDF de tiempos; los resultados y suplementos externos se identifican por separado. La cobertura varía según la categoría y el progreso de la importación.",
        "it": "Fonti: API MotoGP, archivi ufficiali del campionato e PDF dei tempi; risultati e integrazioni esterne sono identificati separatamente. La copertura varia per categoria e avanzamento dell'importazione.",
    },
    "data_quality_title": {
        "en": "📊 Data Quality & Coverage",
        "es": "📊 Calidad y cobertura de datos",
        "it": "📊 Qualità e copertura dati",
    },
    "data_quality_caption": {
        "en": "Coverage reflects imported records in the selected category lineage, not a complete race archive. Effective classifications include official API results and identified external-derived rows/supplements; timing comes from available official PDFs. Source availability and import progress vary by category, season and event.",
        "es": "La cobertura refleja registros importados de la categoría seleccionada, no un archivo completo. Las clasificaciones incluyen resultados oficiales y filas o suplementos externos identificados; los tiempos proceden de los PDF oficiales disponibles. Las fuentes y el progreso varían según la categoría, temporada y evento.",
        "it": "La copertura riflette record importati della categoria selezionata, non un archivio completo. Le classifiche includono risultati ufficiali e righe o integrazioni esterne identificate; i tempi provengono dai PDF ufficiali disponibili. Fonti e avanzamento variano per categoria, stagione ed evento.",
    },
    "classifications": {"en": "Classifications", "es": "Clasificaciones", "it": "Classifiche"},
    "lap_entries": {"en": "Lap entries", "es": "Registros de vueltas", "it": "Registri giri"},
    "sector_entries": {"en": "Sector entries", "es": "Registros de sectores", "it": "Registri settori"},
    "data_coverage_by_year": {
        "en": "Data coverage by season",
        "es": "Cobertura de datos por temporada",
        "it": "Copertura dati per stagione",
    },
    "records": {"en": "Records", "es": "Registros", "it": "Record"},

    # --- Pilot Rhythm ---
    "rhythm_title": {"en": "🎯 Pilot Rhythm — Best-N Lap Comparison", "es": "🎯 Ritmo de piloto — Comparación de N mejores vueltas", "it": "🎯 Ritmo Pilota — Confronto N Migliori Giri"},
    "rhythm_caption": {
        "en": "Each rider's N fastest laps. Cells colored 🟢 fastest → 🔴 slowest.",
        "es": "Las N vueltas más rápidas de cada piloto. Celdas coloreadas de 🟢 más rápido → 🔴 más lento.",
        "it": "I N giri più veloci di ogni pilota. Celle colorate da 🟢 più veloce → 🔴 più lento.",
    },
    "best_n_laps": {"en": "Best N laps", "es": "N mejores vueltas", "it": "N migliori giri"},
    "avg_best_laps": {
        "en": "Average of {n} Best Laps — Gap to Fastest",
        "es": "Promedio de las {n} mejores vueltas — Diferencia al más rápido",
        "it": "Media dei {n} Migliori Giri — Distacco dal Più Veloce",
    },

    # --- Lap Times ---
    "laptimes_title": {"en": "🏎 Lap Time Evolution", "es": "🏎 Evolución de tiempos por vuelta", "it": "🏎 Evoluzione Tempi sul Giro"},
    "lap_time_per_lap": {"en": "Lap Time per Lap", "es": "Tiempo por vuelta", "it": "Tempo per Giro"},
    "cumulative_gap": {"en": "Cumulative Gap to Virtual Leader", "es": "Diferencia acumulada al líder virtual", "it": "Distacco Cumulativo dal Leader Virtuale"},

    # --- Position Battle ---
    "position_title": {"en": "📍 Position Battle — Lap by Lap", "es": "📍 Batalla de posiciones — Vuelta a vuelta", "it": "📍 Battaglia Posizioni — Giro per Giro"},
    "position_caption": {
        "en": "Positions are reconstructed at each completed lap from elapsed timing. Starting-grid positions are not inferred from Q2.",
        "es": "Posiciones reconstruidas al completar cada vuelta. No se deduce la parrilla de Q2.",
        "it": "Posizioni ricostruite a ogni giro completato. La griglia non viene dedotta dalla Q2.",
    },
    "position_per_lap": {"en": "Position per Lap", "es": "Posición por vuelta", "it": "Posizione per Giro"},

    # --- Classification ---
    "classification_title": {"en": "🏆 Classification", "es": "🏆 Clasificación", "it": "🏆 Classifica"},

    # --- Championship ---
    "championship_title": {"en": "🌍 Championship", "es": "🌍 Campeonato", "it": "🌍 Campionato"},
    "official_final_standings": {
        "en": "Official final standings",
        "es": "Clasificación final oficial",
        "it": "Classifica finale ufficiale",
    },
    "official_current_standings": {
        "en": "Official current standings (not final)",
        "es": "Clasificación oficial actual (no final)",
        "it": "Classifica ufficiale attuale (non finale)",
    },
    "official_unconfirmed_standings": {
        "en": "Official standings (final snapshot unverified)",
        "es": "Clasificación oficial (instantánea final sin verificar)",
        "it": "Classifica ufficiale (istantanea finale non verificata)",
    },
    "season_finality_confirmed": {
        "en": "Reviewed final-import confirmation matches this season/class snapshot. Championship finality does not establish complete race or timing archives.",
        "es": "La confirmación revisada de importación final coincide con esta instantánea de temporada y categoría. La finalización del campeonato no garantiza archivos completos de carreras o tiempos.",
        "it": "La conferma verificata dell'importazione finale corrisponde a questa istantanea di stagione e categoria. La conclusione del campionato non garantisce archivi completi di gare o tempi.",
    },
    "season_finality_unknown": {
        "en": "No matching reviewed final-import confirmation is available for this stored season/class standings snapshot. This does not indicate whether this season has ended. Race and timing archive coverage is assessed separately.",
        "es": "No hay una confirmación revisada de importación final que coincida con esta instantánea almacenada de clasificación de temporada y categoría. Esto no indica si la temporada ha terminado. La cobertura de archivos de carreras y tiempos se evalúa por separado.",
        "it": "Non è disponibile una conferma verificata dell'importazione finale per questa istantanea memorizzata della classifica di stagione e categoria. Questo non indica se la stagione è terminata. La copertura degli archivi di gare e tempi viene valutata separatamente.",
    },
    "season_status_error": {
        "en": "Cannot verify season lifecycle status: {reason}",
        "es": "No se puede verificar el estado de la temporada: {reason}",
        "it": "Impossibile verificare lo stato della stagione: {reason}",
    },
    "official_standings_method": {
        "en": "Imported official positions and points are authoritative, including official tie-breaking. Current standings are snapshots, not live or necessarily final. Progress charts use imported race points only.",
        "es": "Las posiciones y puntos oficiales importados son la referencia, incluidos los desempates. La clasificación actual es una instantánea, no en directo ni necesariamente final. Los gráficos usan solo puntos de carreras importadas.",
        "it": "Posizioni e punti ufficiali importati sono autorevoli, inclusi gli spareggi. La classifica attuale è un'istantanea, non in diretta né necessariamente finale. I grafici usano solo punti delle gare importate.",
    },
    "official_points_verification_warning": {
        "en": "The official final scores listed below increase down the official ranking. Period scoring rules or source discrepancies may explain this; verify the source before comparing points. Official positions and supplied scores are preserved unchanged. Derived gaps, title margins and points progression remain unavailable for the affected seasons.",
        "es": "Los puntos finales oficiales que se muestran abajo aumentan al descender en la clasificación. Puede deberse a las reglas de la época o a discrepancias de la fuente; verifique la fuente antes de comparar puntos. Se conservan las posiciones y puntos suministrados sin cambios. Las diferencias, márgenes del título y progresiones de puntos siguen sin estar disponibles para las temporadas afectadas.",
        "it": "I punteggi finali ufficiali elencati sotto aumentano scendendo nella classifica. Le regole dell'epoca o discrepanze della fonte possono spiegarlo; verificare la fonte prima di confrontare i punti. Posizioni e punteggi forniti sono conservati invariati. Distacchi, margini del titolo e progressioni di punti restano indisponibili per le stagioni interessate.",
    },
    "source_points_verification": {
        "en": "Source points (verification needed)",
        "es": "Puntos de la fuente (requieren verificación)",
        "it": "Punti della fonte (da verificare)",
    },
    "standings_source": {"en": "Standings source", "es": "Fuente del campeonato", "it": "Fonte della classifica"},
    "historical_points_1970_350": {
        "en": "1970 350cc: the official source reports 9 and 28 points for Agostini and Carruthers; independent historical standings report 90 and 58 counted points. Only the best six races counted. Other official entries remain unverified.",
        "es": "350cc de 1970: la fuente oficial indica 9 y 28 puntos para Agostini y Carruthers; otras clasificaciones históricas indican 90 y 58 puntos computables. Solo contaban las seis mejores carreras. Las demás cifras oficiales siguen sin verificarse.",
        "it": "350cc 1970: la fonte ufficiale riporta 9 e 28 punti per Agostini e Carruthers; altre classifiche storiche riportano 90 e 58 punti validi. Contavano solo le sei migliori gare. Gli altri dati ufficiali restano da verificare.",
    },
    "alternative_standings_sources": {"en": "Alternative sources", "es": "Fuentes alternativas", "it": "Fonti alternative"},
    "historical_corrected_standings_method": {
        "en": "Official final positions are shown with the indicated independent score corrections. Race classifications remain incomplete; unknown points and timing are unavailable, not zero. No championship progression is inferred from partial race scores.",
        "es": "Las posiciones finales oficiales se muestran con las correcciones independientes indicadas. Los resultados de carreras siguen incompletos; los puntos y tiempos desconocidos no son cero. No se deduce la progresión del campeonato de resultados parciales.",
        "it": "Le posizioni finali ufficiali sono mostrate con le correzioni indipendenti indicate. I risultati delle gare restano incompleti; punti e tempi sconosciuti non sono zero. Non si deduce l'andamento del campionato dai risultati parziali.",
    },
    "historical_standings_method": {
        "en": "Official final positions and season scores for the selected category use the counting rules of the period. These finals are separate from augmented race classifications, which may contain verified external point facts and corroborated missing rows but remain incomplete. Unknown points and lap/sector timing are unavailable, not zero. No cumulative progression or championship title is inferred from partial race scores.",
        "es": "Las posiciones y puntos finales oficiales de la categoría seleccionada usan las reglas de la época. Son distintos de los resultados de carreras ampliados con puntos externos verificados y filas ausentes corroboradas, que pueden seguir incompletos. Los puntos y tiempos desconocidos no son cero. No se deducen progresiones ni títulos de puntos parciales.",
        "it": "Posizioni e punteggi finali ufficiali della categoria selezionata usano le regole dell'epoca. Sono distinti dai risultati delle gare integrati con punti esterni verificati e righe mancanti corroborate, che possono restare incompleti. Punti e tempi sconosciuti non sono zero. Non si deducono progressioni né titoli da punteggi parziali.",
    },
    "historical_standings_missing": {
        "en": "Official final standings are unavailable for this category and season. Race archives may still exist; partial or augmented race scores are not used to infer a championship title.",
        "es": "La clasificación final oficial no está disponible para esta categoría y temporada. Puede haber archivos de carreras; los puntos parciales o ampliados no se usan para deducir un título.",
        "it": "La classifica finale ufficiale non è disponibile per questa categoria e stagione. Possono esistere archivi delle gare; punteggi parziali o integrati non sono usati per dedurre un titolo.",
    },
    "championship_caption": {
        "en": "Points accumulated after each race weekend (Race + Sprint).",
        "es": "Puntos acumulados después de cada fin de semana de carrera (carrera + Sprint).",
        "it": "Punti accumulati dopo ogni weekend di gara (Gara + Sprint).",
    },
    "championship_position_per_race": {"en": "Championship Position per Race", "es": "Posición en el campeonato por carrera", "it": "Posizione Campionato per Gara"},
    "cumulative_points": {"en": "Cumulative Points", "es": "Puntos acumulados", "it": "Punti Cumulativi"},
    "current_standings": {"en": "Current Standings", "es": "Clasificación actual", "it": "Classifica Attuale"},
    "show_top_n": {"en": "Show top N riders", "es": "Mostrar los N primeros pilotos", "it": "Mostra i primi N piloti"},

    # --- Reliability ---
    "reliability_title": {"en": "🔧 Reliability — Race Finishes vs DNFs", "es": "🔧 Fiabilidad — Finalizaciones vs abandonos", "it": "🔧 Affidabilità — Arrivi vs Ritiri"},
    "reliability_caption": {
        "en": "**DNF** = Did Not Finish (crashed or mechanical failure). **DNF Lap 1** = out on first lap. **DNS** = Did Not Start.",
        "es": "**DNF** = No finalizó (caída o fallo mecánico). **DNF Vuelta 1** = abandono en primera vuelta. **DNS** = No salió.",
        "it": "**DNF** = Non ha Finito (caduta o guasto meccanico). **DNF Giro 1** = uscito al primo giro. **DNS** = Non Partito.",
    },

    # --- No data / info messages ---
    "no_data": {"en": "No data", "es": "Sin datos", "it": "Nessun dato"},
    "no_data_load": {
        "en": "No data. Run `python load_to_sql.py --years 2021-2026`",
        "es": "Sin datos. Ejecute `python load_to_sql.py --years 2021-2026`",
        "it": "Nessun dato. Esegui `python load_to_sql.py --years 2021-2026`",
    },
    "no_events_for_year": {"en": "No events for {year}", "es": "No hay eventos para {year}", "it": "Nessun evento per {year}"},
    "no_sessions": {"en": "No sessions", "es": "No hay sesiones", "it": "Nessuna sessione"},
    "no_race_sprint_sessions": {"en": "No race/sprint sessions", "es": "No hay sesiones de carrera/sprint", "it": "Nessuna sessione gara/sprint"},
    "no_lap_data": {"en": "No lap data", "es": "No hay datos de vueltas", "it": "Nessun dato sui giri"},
    "no_position_data": {"en": "No position data", "es": "No hay datos de posición", "it": "Nessun dato posizione"},
    "no_race_lap_data": {"en": "No race lap data", "es": "No hay datos de vueltas de carrera", "it": "Nessun dato giri gara"},
    "not_enough_data": {"en": "Not enough data", "es": "No hay suficientes datos", "it": "Dati insufficienti"},
    "no_speed_data": {"en": "No speed data", "es": "No hay datos de velocidad", "it": "Nessun dato velocità"},
    "no_race_sprint_data_for_year": {"en": "No race/sprint data for {year}", "es": "No hay datos de carrera/sprint para {year}", "it": "Nessun dato gara/sprint per {year}"},
    "no_race_data_selected": {"en": "No race data for selected seasons", "es": "No hay datos de carrera para las temporadas seleccionadas", "it": "Nessun dato gara per le stagioni selezionate"},
    "no_grid_race_data": {"en": "No grid + race data available", "es": "No hay datos de parrilla + carrera disponibles", "it": "Nessun dato griglia + gara disponibile"},
    "no_race_data": {"en": "No race data", "es": "No hay datos de carrera", "it": "Nessun dato gara"},
    "no_riders": {"en": "No riders", "es": "No hay pilotos", "it": "Nessun pilota"},
    "no_data_for_pilot": {"en": "No data for {pilot}", "es": "No hay datos para {pilot}", "it": "Nessun dato per {pilot}"},
    "no_qualifying_data": {"en": "No qualifying data", "es": "No hay datos de clasificación", "it": "Nessun dato qualifiche"},
    "select_rider": {"en": "Select at least one rider", "es": "Seleccione al menos un piloto", "it": "Seleziona almeno un pilota"},
    "select_season": {"en": "Select at least one season", "es": "Seleccione al menos una temporada", "it": "Seleziona almeno una stagione"},

    # --- App title / page ---
    "page_title": {"en": "MotoGP Dashboard", "es": "Panel MotoGP", "it": "Dashboard MotoGP"},
    "app_title": {"en": "MotoGP Race Desk", "es": "MotoGP · Centro de análisis", "it": "MotoGP · Centro analisi"},

    # --- Sidebar / context ---
    "air_label": {"en": "Air", "es": "Aire", "it": "Aria"},
    "track_label": {"en": "Track", "es": "Pista", "it": "Pista"},
    "all_sessions_label": {"en": "All Sessions", "es": "Todas las sesiones", "it": "Tutte le Sessioni"},
    "all_seasons_label": {"en": "All Seasons", "es": "Todas las temporadas", "it": "Tutte le Stagioni"},
    "all_gp_scope": {"en": "🏁 All Grand Prix — {scope}", "es": "🏁 Todos los Grandes Premios — {scope}", "it": "🏁 Tutti i Gran Premi — {scope}"},
    "seasons_in_db": {"en": "Seasons in database: {seasons}", "es": "Temporadas en la base de datos: {seasons}", "it": "Stagioni nel database: {seasons}"},

    # --- Home page metrics ---
    "metric_seasons": {"en": "🗓 Seasons", "es": "🗓 Temporadas", "it": "🗓 Stagioni"},
    "home_seasons_subheader": {"en": "📅 Seasons {min_year} — {max_year}", "es": "📅 Temporadas {min_year} — {max_year}", "it": "📅 Stagioni {min_year} — {max_year}"},

    # --- Lap Distribution ---
    "distribution_title": {"en": "📊 Lap Time Distribution", "es": "📊 Distribución de tiempos por vuelta", "it": "📊 Distribuzione Tempi sul Giro"},
    "distribution_caption": {
        "en": "How consistent is each rider? Narrow distributions = steady pace. Wide distributions = variable performance. Dots show individual laps.",
        "es": "¿Qué tan consistente es cada piloto? Distribuciones estrechas = ritmo estable. Distribuciones amplias = rendimiento variable. Los puntos muestran vueltas individuales.",
        "it": "Quanto è costante ogni pilota? Distribuzioni strette = ritmo costante. Distribuzioni ampie = prestazioni variabili. I punti mostrano i singoli giri.",
    },
    "chart_type": {"en": "Chart type", "es": "Tipo de gráfico", "it": "Tipo di grafico"},
    "chart_violin": {"en": "Violin", "es": "Violín", "it": "Violino"},
    "chart_box_strip": {"en": "Box + Strip", "es": "Box + strip", "it": "Box + Strip"},
    "chart_ridge": {"en": "Ridge (Histogram)", "es": "Ridge (histograma)", "it": "Ridge (Istogramma)"},
    "violin_explanation": {
        "en": "The **violin plot** shows the distribution of lap times for each rider. The wider the shape at a given time, the more laps were completed near that pace. A **tall, narrow violin** means the rider was very consistent. A **wide, spread-out violin** means lap times varied a lot. The **white box** inside shows the middle 50% of lap times, the **horizontal line** inside the box is the median (typical) lap, and the **dots** are individual laps.",
        "es": "El **gráfico de violín** muestra la distribución de los tiempos por vuelta de cada piloto. Cuanto más ancha es la forma en un tiempo dado, más vueltas se completaron cerca de ese ritmo. Un **violín alto y estrecho** significa que el piloto fue muy consistente. Un **violín ancho y disperso** significa que los tiempos variaron mucho. La **caja blanca** interior muestra el 50% central de los tiempos, la **línea horizontal** dentro de la caja es la mediana (vuelta típica) y los **puntos** son vueltas individuales.",
        "it": "Il **grafico a violino** mostra la distribuzione dei tempi sul giro per ogni pilota. Più la forma è larga a un dato tempo, più giri sono stati completati a quel ritmo. Un **violino alto e stretto** indica grande costanza. Un **violino largo e sparso** indica tempi molto variabili. La **casella bianca** interna mostra il 50% centrale dei tempi, la **linea orizzontale** nella casella è la mediana (giro tipico) e i **punti** sono i singoli giri.",
    },
    "violin_plot_title": {"en": "Lap Time Distribution (Violin Plot)", "es": "Distribución de tiempos (gráfico de violín)", "it": "Distribuzione Tempi (Grafico a Violino)"},
    "box_explanation": {
        "en": "The **box plot** summarizes each rider's lap times. The **box** spans from the 25th to the 75th percentile (the middle half of all laps). The **line in the middle** of the box is the median lap time. The **whiskers** extend to the fastest and slowest non-outlier laps. Each **dot** is an individual lap — clusters of dots show where the rider spent most of their time.",
        "es": "El **diagrama de caja** resume los tiempos de cada piloto. La **caja** abarca del percentil 25 al 75 (la mitad central de todas las vueltas). La **línea central** de la caja es el tiempo mediano. Los **bigotes** se extienden hasta las vueltas más rápidas y lentas sin atípicos. Cada **punto** es una vuelta individual — las agrupaciones muestran dónde pasó más tiempo el piloto.",
        "it": "Il **box plot** riassume i tempi di ogni pilota. La **casella** va dal 25° al 75° percentile (la metà centrale di tutti i giri). La **linea centrale** è il tempo mediano. I **baffi** si estendono ai giri più veloci e lenti non anomali. Ogni **punto** è un singolo giro — i raggruppamenti mostrano dove il pilota ha trascorso più tempo.",
    },
    "box_strip_title": {"en": "Lap Time Distribution (Box + Strip Plot)", "es": "Distribución de tiempos (box + strip)", "it": "Distribuzione Tempi (Box + Strip)"},
    "ridge_explanation": {
        "en": "The **ridge plot** stacks each rider's lap time distribution horizontally. The **peaks** show the most common lap times — a single sharp peak means the rider was very consistent, while multiple peaks or a flat shape indicate variable pace (e.g., different tyre stints or changing conditions). The **dashed line** marks the mean (average) lap time.",
        "es": "El **gráfico ridge** apila horizontalmente la distribución de tiempos de cada piloto. Los **picos** muestran los tiempos más comunes — un pico agudo único significa alta consistencia, mientras que múltiples picos o forma plana indican ritmo variable (p.ej., diferentes stints de neumáticos o condiciones cambiantes). La **línea discontinua** marca el tiempo medio.",
        "it": "Il **grafico ridge** sovrappone orizzontalmente la distribuzione dei tempi di ogni pilota. I **picchi** mostrano i tempi più frequenti — un singolo picco netto indica grande costanza, mentre picchi multipli o forma piatta indicano ritmo variabile (es. stint diversi o condizioni mutevoli). La **linea tratteggiata** segna il tempo medio.",
    },
    "ridge_plot_title": {"en": "Lap Time Ridge Plot", "es": "Gráfico ridge de tiempos", "it": "Grafico Ridge dei Tempi"},
    "lap_time_s": {"en": "Lap Time (s)", "es": "Tiempo por vuelta (s)", "it": "Tempo sul Giro (s)"},
    "time_s": {"en": "Time (s)", "es": "Tiempo (s)", "it": "Tempo (s)"},
    "consistency_stats": {"en": "Consistency Statistics", "es": "Estadísticas de consistencia", "it": "Statistiche di Costanza"},
    "consistency_explanation": {
        "en": "Key numbers for each rider's lap times: **Median** = the middle lap time (half the laps were faster, half slower). **Std Dev** = standard deviation — a measure of how much lap times vary (lower = more consistent). **Range** = difference between fastest and slowest lap.",
        "es": "Números clave para los tiempos de cada piloto: **Mediana** = el tiempo central (la mitad de las vueltas fueron más rápidas, la otra mitad más lentas). **Desv. Est.** = desviación estándar — medida de la variación de los tiempos (menor = más consistente). **Rango** = diferencia entre la vuelta más rápida y la más lenta.",
        "it": "Numeri chiave per i tempi di ogni pilota: **Mediana** = il tempo centrale (metà giri più veloci, metà più lenti). **Dev. Std.** = deviazione standard — misura della variazione dei tempi (minore = più costante). **Range** = differenza tra il giro più veloce e il più lento.",
    },
    "sector_clustering": {"en": "Sector Time Clustering", "es": "Agrupación de tiempos por sector", "it": "Raggruppamento Tempi Settore"},
    "sector_clustering_explanation": {
        "en": "Each **dot** represents one lap's time through a specific sector of the circuit. A **tight cluster** of dots means the rider is very consistent in that sector. **Spread-out dots** mean the rider's time varies — possibly due to mistakes, traffic, or tyre degradation. Compare riders to see who is strongest in each sector.",
        "es": "Cada **punto** representa el tiempo de una vuelta en un sector específico del circuito. Un **grupo compacto** de puntos significa que el piloto es muy consistente en ese sector. **Puntos dispersos** indican tiempos variables — posiblemente por errores, tráfico o degradación de neumáticos. Compare pilotos para ver quién es más fuerte en cada sector.",
        "it": "Ogni **punto** rappresenta il tempo di un giro in un settore specifico del circuito. Un **gruppo compatto** di punti indica grande costanza in quel settore. **Punti sparsi** indicano tempi variabili — probabilmente per errori, traffico o degrado gomme. Confronta i piloti per vedere chi è più forte in ogni settore.",
    },
    "sector_label": {"en": "Sector", "es": "Sector", "it": "Settore"},
    "sector_time_distribution": {"en": "Sector {num} Time Distribution", "es": "Distribución de tiempos del sector {num}", "it": "Distribuzione Tempi Settore {num}"},
    "sector_time_s": {"en": "{sector} Time (s)", "es": "Tiempo {sector} (s)", "it": "Tempo {sector} (s)"},

    # --- Sector Heatmap ---
    "sector_analysis_title": {"en": "⏱ Sector Time Analysis", "es": "⏱ Análisis de tiempos por sector", "it": "⏱ Analisi Tempi Settore"},
    "best_sector_times_delta": {"en": "Best Sector Times (delta from fastest)", "es": "Mejores tiempos por sector (delta del más rápido)", "it": "Migliori Tempi Settore (delta dal più veloce)"},
    "ideal_vs_actual": {"en": "Ideal Lap vs Actual Best Lap", "es": "Vuelta ideal vs mejor vuelta real", "it": "Giro Ideale vs Miglior Giro Reale"},

    # --- Tyre Degradation ---
    "tyre_degradation_title": {"en": "🛞 Tyre Degradation Curves", "es": "🛞 Curvas de degradación de neumáticos", "it": "🛞 Curve Degrado Gomme"},
    "lap_time_vs_tyre": {"en": "Lap Time vs Laps on Tyre", "es": "Tiempo por vuelta vs vueltas con el neumático", "it": "Tempo sul Giro vs Giri con la Gomma"},
    "laps_on_tyre": {"en": "Laps on Tyre", "es": "Vueltas con el neumático", "it": "Giri con la Gomma"},

    # --- Tyre Whisperers ---
    "tyre_whisperer_header": {"en": "🧙 Tyre Whisperers — {year}", "es": "🧙 Susurradores de neumáticos — {year}", "it": "🧙 Sussurratori di Gomme — {year}"},
    "tyre_whisperer_caption": {
        "en": "**Who manages tyres best during a race?** For each race, we compare each rider's lap time in the first third of the race vs the last third. A rider who loses less time (or even gains) relative to the field average is a better tyre manager. The **Tyre Whisperer Score** = how much less degradation (in seconds/lap) a rider has compared to the field average. Positive = better than average tyre management.",
        "es": "**¿Quién gestiona mejor los neumáticos durante una carrera?** para cada carrera, comparamos el tiempo por vuelta de cada piloto en el primer tercio vs el último tercio. Un piloto que pierde menos tiempo (o incluso gana) en relación al promedio del campo es mejor gestor de neumáticos. El **Tyre Whisperer Score** = cuánta menos degradación (en segundos/vuelta) tiene un piloto respecto al promedio. Positivo = mejor gestión que el promedio.",
        "it": "**Chi gestisce meglio le gomme durante una gara?** Per ogni gara, confrontiamo il tempo sul giro di ogni pilota nel primo terzo vs l'ultimo terzo. Un pilota che perde meno tempo (o addirittura guadagna) rispetto alla media del campo è un miglior gestore di gomme. Il **Tyre Whisperer Score** = quanta meno degradazione (in secondi/giro) ha un pilota rispetto alla media. Positivo = gestione superiore alla media.",
    },
    "tyre_whisperer_ranking": {"en": "Season Tyre Whisperer Ranking", "es": "Ranking de susurradores de la temporada", "it": "Classifica Sussurratori della Stagione"},
    "tyre_whisperer_score_title": {
        "en": "{year} Tyre Whisperer Score (avg seconds/lap better than field)",
        "es": "{year} Tyre Whisperer Score (promedio segundos/vuelta mejor que el campo)",
        "it": "{year} Tyre Whisperer Score (media secondi/giro meglio del campo)",
    },
    "advantage_s_lap": {"en": "Advantage (s/lap)", "es": "Ventaja (s/vuelta)", "it": "Vantaggio (s/giro)"},
    "per_race_tyre_advantage": {"en": "Per-Race Tyre Management Advantage", "es": "Ventaja de gestión de neumáticos por carrera", "it": "Vantaggio Gestione Gomme per Gara"},
    "tyre_advantage_caption": {
        "en": "Green = less degradation than the field. Red = more degradation. Values in seconds/lap.",
        "es": "Verde = menos degradación que el campo. Rojo = más degradación. Valores en segundos/vuelta.",
        "it": "Verde = meno degrado del campo. Rosso = più degrado. Valori in secondi/giro.",
    },
    "detailed_scores": {"en": "Detailed Scores", "es": "Puntuaciones detalladas", "it": "Punteggi Dettagliati"},
    "tyre_advantage_col": {"en": "Tyre Advantage (s/lap)", "es": "Ventaja neumáticos (s/vuelta)", "it": "Vantaggio Gomme (s/giro)"},
    "avg_degradation_col": {"en": "Avg Degradation (s/lap)", "es": "Degradación media (s/vuelta)", "it": "Degrado Medio (s/giro)"},
    "how_calculated": {"en": "How is this calculated?", "es": "¿Cómo se calcula?", "it": "Come viene calcolato?"},
    "tyre_calculation_explanation": {
        "en": """**For each race:**
1. Split each rider's laps into first ⅓ and last ⅓
2. Calculate **degradation** = avg lap time (last ⅓) − avg lap time (first ⅓)
3. Calculate **field average degradation** across all riders in that race
4. **Advantage** = field avg degradation − rider's degradation

**A positive advantage means the rider's tyres degraded less than the average rider** —
they were faster relative to the field in the closing laps.

**Season score** = average advantage across all races (minimum 3 races required).

*Outlier laps (>10% slower than rider's median) are excluded to filter crashes/incidents.*""",
        "es": """**Para cada carrera:**
1. Dividir las vueltas de cada piloto en primer ⅓ y último ⅓
2. Calcular **degradación** = tiempo medio (último ⅓) − tiempo medio (primer ⅓)
3. Calcular **degradación media del campo** entre todos los pilotos en esa carrera
4. **Ventaja** = degradación media del campo − degradación del piloto

**Una ventaja positiva significa que los neumáticos del piloto se degradaron menos que el promedio** —
fue más rápido relativo al campo en las últimas vueltas.

**Puntuación de temporada** = ventaja media en todas las carreras (mínimo 3 carreras requeridas).

*Vueltas atípicas (>10% más lentas que la mediana del piloto) se excluyen para filtrar caídas/incidentes.*""",
        "it": """**Per ogni gara:**
1. Dividere i giri di ogni pilota in primo ⅓ e ultimo ⅓
2. Calcolare **degrado** = tempo medio (ultimo ⅓) − tempo medio (primo ⅓)
3. Calcolare **degrado medio del campo** tra tutti i piloti in quella gara
4. **Vantaggio** = degrado medio del campo − degrado del pilota

**Un vantaggio positivo significa che le gomme del pilota si sono degradate meno della media** —
era più veloce rispetto al campo negli ultimi giri.

**Punteggio stagionale** = vantaggio medio in tutte le gare (minimo 3 gare richieste).

*Giri anomali (>10% più lenti della mediana del pilota) sono esclusi per filtrare cadute/incidenti.*""",
    },

    # --- Speed Trap ---
    "speed_trap_title": {"en": "⚡ Speed Trap Analysis", "es": "⚡ Análisis de trampa de velocidad", "it": "⚡ Analisi Speed Trap"},
    "riders_leave_empty": {"en": "Riders (leave empty for all)", "es": "Pilotos (dejar vacío para todos)", "it": "Piloti (lascia vuoto per tutti)"},
    "max_speed_per_rider": {"en": "Maximum Speed per Rider", "es": "Velocidad máxima por piloto", "it": "Velocità Massima per Pilota"},
    "speed_distribution": {"en": "Speed Distribution", "es": "Distribución de velocidad", "it": "Distribuzione Velocità"},
    "speed_across_gp": {"en": "Speed across Grand Prix", "es": "Velocidad en los Grandes Premios", "it": "Velocità nei Gran Premi"},
    "speed_per_lap": {"en": "Speed per Lap", "es": "Velocidad por vuelta", "it": "Velocità per Giro"},
    "kmh": {"en": "km/h", "es": "km/h", "it": "km/h"},

    # --- Classification ---
    "classification_header": {"en": "🏆 Classification — {session}", "es": "🏆 Clasificación — {session}", "it": "🏆 Classifica — {session}"},

    # --- Championship ---
    "championship_header": {"en": "🌍 {year} Championship", "es": "🌍 Campeonato {year}", "it": "🌍 Campionato {year}"},
    "championship_pos_title": {
        "en": "{year} Championship Position after Each Race",
        "es": "Posición en el campeonato {year} tras cada carrera",
        "it": "Posizione Campionato {year} dopo Ogni Gara",
    },
    "championship_pts_title": {
        "en": "{year} Cumulative Championship Points",
        "es": "Puntos acumulados del campeonato {year}",
        "it": "Punti Cumulativi Campionato {year}",
    },
    "grand_prix_label": {"en": "Grand Prix", "es": "Gran Premio", "it": "Gran Premio"},
    "championship_position_label": {"en": "Championship Position", "es": "Posición en el campeonato", "it": "Posizione Campionato"},

    # --- Reliability ---
    "reliability_caption_text": {
        "en": "**DNF** = Did Not Finish (rider started but crashed or had a mechanical failure). **DNF Lap 1** = crashed/out on the first lap. **DNS** = Did Not Start (rider was entered but didn't take the start).",
        "es": "**DNF** = No finalizó (el piloto salió pero cayó o tuvo un fallo mecánico). **DNF Vuelta 1** = caída/abandono en la primera vuelta. **DNS** = No salió (el piloto estaba inscrito pero no tomó la salida).",
        "it": "**DNF** = Non ha Finito (il pilota è partito ma è caduto o ha avuto un guasto meccanico). **DNF Giro 1** = caduta/uscita al primo giro. **DNS** = Non Partito (il pilota era iscritto ma non ha preso il via).",
    },
    "race_outcomes_title": {
        "en": "Race Outcomes ({years})",
        "es": "Resultados de carreras ({years})",
        "it": "Risultati Gare ({years})",
    },
    "outcome": {"en": "Outcome", "es": "Resultado", "it": "Risultato"},
    "finish_rate_by_season": {"en": "Finish Rate by Season", "es": "Tasa de finalización por temporada", "it": "Tasso Completamento per Stagione"},
    "finish_rate_heatmap_title": {
        "en": "Finish Rate % by Season (🟢 100% → 🔴 0%)",
        "es": "Tasa de finalización % por temporada (🟢 100% → 🔴 0%)",
        "it": "Tasso Completamento % per Stagione (🟢 100% → 🔴 0%)",
    },

    # --- Teams & Constructors ---
    "teams_constructors_header": {"en": "🏢 Teams & Constructors — {year}", "es": "🏢 Equipos y constructores — {year}", "it": "🏢 Team e Costruttori — {year}"},
    "view_label": {"en": "View", "es": "Vista", "it": "Vista"},
    "teams_label": {"en": "Teams", "es": "Equipos", "it": "Team"},
    "constructors_label": {"en": "Constructors", "es": "Constructores", "it": "Costruttori"},
    "team_performance": {"en": "Team Performance (Sum of Rider Points)", "es": "Rendimiento de equipos (suma de puntos de pilotos)", "it": "Prestazioni Team (Somma Punti Piloti)"},
    "team_points_title": {"en": "{year} Team Points (rider breakdown)", "es": "Puntos de equipos {year} (desglose por piloto)", "it": "Punti Team {year} (dettaglio piloti)"},
    "total_points_label": {"en": "Total Points", "es": "Puntos totales", "it": "Punti Totali"},
    "team_progression": {"en": "Team Championship Progression", "es": "Progresión del campeonato de equipos", "it": "Progressione Campionato Team"},
    "team_pts_progression_title": {"en": "{year} Team Points Progression", "es": "Progresión de puntos de equipos {year}", "it": "Progressione Punti Team {year}"},
    "cumulative_points_label": {"en": "Cumulative Points", "es": "Puntos acumulados", "it": "Punti Cumulativi"},
    "team_standings": {"en": "Team Standings", "es": "Clasificación de equipos", "it": "Classifica Team"},
    "constructor_performance": {"en": "Constructor Performance (Average Points per Rider)", "es": "Rendimiento de constructores (media de puntos por piloto)", "it": "Prestazioni Costruttori (Media Punti per Pilota)"},
    "constructor_performance_caption": {
        "en": "Average points per rider — fair comparison across constructors with different number of riders.",
        "es": "Media de puntos por piloto — comparación justa entre constructores con diferente número de pilotos.",
        "it": "Media punti per pilota — confronto equo tra costruttori con diverso numero di piloti.",
    },
    "avg_points_per_rider": {"en": "Avg Points per Rider", "es": "Media de puntos por piloto", "it": "Media Punti per Pilota"},
    "total_points_all_riders": {"en": "Total Points (all riders)", "es": "Puntos totales (todos los pilotos)", "it": "Punti Totali (tutti i piloti)"},
    "rider_points_by_constructor": {"en": "Rider Points by Constructor", "es": "Puntos de pilotos por constructor", "it": "Punti Piloti per Costruttore"},
    "constructor_points_breakdown": {"en": "{year} Constructor Points — Rider Breakdown", "es": "Puntos constructor {year} — Desglose por piloto", "it": "Punti Costruttore {year} — Dettaglio Piloti"},
    "constructor_avg_across_seasons": {"en": "Constructor Avg Points per Rider — Across Seasons", "es": "Media de puntos por piloto del constructor — A lo largo de las temporadas", "it": "Media Punti per Pilota del Costruttore — Nelle Stagioni"},
    "constructor_avg_yoy_title": {"en": "Constructor Avg Points per Rider — Year over Year", "es": "Media de puntos por piloto del constructor — Año tras año", "it": "Media Punti per Pilota Costruttore — Anno per Anno"},
    "avg_pts_rider_label": {"en": "Avg Points/Rider", "es": "Media puntos/Piloto", "it": "Media Punti/Pilota"},
    "constructor_summary": {"en": "Constructor Summary", "es": "Resumen de constructores", "it": "Riepilogo Costruttori"},

    # --- Grid Advantage ---
    "grid_advantage_header": {"en": "🏁 Grid Advantage — Does Starting Position Matter?", "es": "🏁 Ventaja de parrilla — ¿Importa la posición de salida?", "it": "🏁 Vantaggio Griglia — Conta la Posizione di Partenza?"},
    "grid_advantage_caption": {
        "en": "What percentage of riders starting from the first Y grid positions finish in the top X? Grid position = Q2 qualifying result.",
        "es": "¿Qué porcentaje de pilotos que salen de las primeras Y posiciones de parrilla terminan en el top X? Posición de parrilla = resultado de Q2.",
        "it": "Quale percentuale di piloti partendo dalle prime Y posizioni in griglia arriva nella top X? Posizione in griglia = risultato qualifiche Q2.",
    },
    "race_type_label": {"en": "Race type", "es": "Tipo de carrera", "it": "Tipo di gara"},
    "main_race": {"en": "Main Race", "es": "Carrera principal", "it": "Gara Principale"},
    "sprint_race": {"en": "Sprint Race", "es": "Carrera Sprint", "it": "Gara Sprint"},
    "both": {"en": "Both", "es": "Ambas", "it": "Entrambe"},
    "finish_top_x": {"en": "Finish in top X positions", "es": "Terminar en las X primeras posiciones", "it": "Arrivare nelle prime X posizioni"},
    "starting_from_y": {"en": "First Y qualifying-proxy positions", "es": "Primeras Y posiciones del orden aproximado", "it": "Prime Y posizioni dell'ordine indicativo"},
    "grid_pct_of_riders": {
        "en": "of recorded starters in the qualifying-proxy <b>top {max_y}</b> finished in the <b>top {top_x}</b>",
        "es": "de participantes registrados en el <b>top {max_y}</b> del orden aproximado acabaron en el <b>top {top_x}</b>",
        "it": "dei partenti registrati nella <b>top {max_y}</b> dell'ordine indicativo hanno chiuso nella <b>top {top_x}</b>",
    },
    "grid_pct_starts": {"en": "({count} out of {total} starts)", "es": "({count} de {total} salidas)", "it": "({count} su {total} partenze)"},
    "grid_pct_title": {
        "en": "% finishing top {top_x} from the qualifying-proxy top Y",
        "es": "% que acaba en top {top_x} desde el top Y del orden aproximado",
        "it": "% nella top {top_x} dalla top Y dell'ordine indicativo",
    },
    "finished_top_x_pct": {"en": "Finished top {top_x} %", "es": "Terminaron top {top_x} %", "it": "Chiuso top {top_x} %"},
    "grid_finish_frequency": {"en": "Qualifying Proxy → Classified Finish (Frequency)", "es": "Orden aproximado → Resultado clasificado (frecuencia)", "it": "Ordine indicativo → Arrivo classificato (frequenza)"},
    "grid_finish_frequency_caption": {
        "en": "Recorded classified finishes by qualifying-proxy position. Unclassified starters have no invented finish; they remain in the conversion denominators. Darker = more frequent.",
        "es": "Resultados clasificados por posición aproximada. No se inventan posiciones para no clasificados; permanecen en los denominadores. Más oscuro = más frecuente.",
        "it": "Arrivi classificati per posizione indicativa. Nessuna posizione inventata per i non classificati; restano nei denominatori. Più scuro = più frequente.",
    },
    "grid_vs_finish_freq_title": {"en": "Qualifying Proxy vs Classified Finish", "es": "Orden aproximado frente a resultado clasificado", "it": "Ordine indicativo e arrivo classificato"},
    "finish_position": {"en": "Finish Position", "es": "Posición final", "it": "Posizione Finale"},
    "grid_position": {"en": "Qualifying proxy position", "es": "Posición aproximada de clasificación", "it": "Posizione indicativa di qualifica"},
    "conversion_rate_subheader": {"en": "Top Y Qualifying Proxy → Top X Finish (%)", "es": "Top Y aproximado → Top X final (%)", "it": "Top Y indicativa → Top X finale (%)"},
    "conversion_rate_caption": {
        "en": "For each combination of 'starting from top Y' and 'finishing in top X', what is the conversion rate?",
        "es": "Para cada combinación de 'saliendo del top Y' y 'terminando en el top X', ¿cuál es la tasa de conversión?",
        "it": "Per ogni combinazione di 'partendo dalla top Y' e 'chiudendo nella top X', qual è il tasso di conversione?",
    },
    "conversion_rate_title": {"en": "Conversion: Qualifying-Proxy Top Y → Top X Finish", "es": "Conversión: top Y aproximado → top X final", "it": "Conversione: top Y indicativa → top X finale"},
    "finish_pos_top_x": {"en": "Finish Position (top X)", "es": "Posición final (top X)", "it": "Posizione Finale (top X)"},
    "grid_pos_top_y": {"en": "Grid Position (top Y)", "es": "Posición de parrilla (top Y)", "it": "Posizione Griglia (top Y)"},
    "grid_trend_subheader": {"en": "Grid Advantage Trend Over Seasons", "es": "Tendencia de ventaja de parrilla por temporada", "it": "Tendenza Vantaggio Griglia nelle Stagioni"},
    "grid_trend_caption": {
        "en": "% of top-3 grid starters finishing in top {top_x} — is pole becoming more/less decisive?",
        "es": "% de los que salen del top-3 de parrilla terminando en top {top_x} — ¿la pole es cada vez más/menos decisiva?",
        "it": "% di partenti dalla top-3 in griglia che chiudono nella top {top_x} — la pole diventa più/meno decisiva?",
    },
    "front_row_conversion_title": {"en": "Front Row → Top {top_x} Conversion Rate by Season", "es": "Primera fila → Top {top_x} tasa de conversión por temporada", "it": "Prima Fila → Top {top_x} Tasso Conversione per Stagione"},

    # --- Circuits ---
    "circuit_analysis_header": {"en": "🏟 Circuit Analysis", "es": "🏟 Análisis de circuitos", "it": "🏟 Analisi Circuiti"},
    "circuit_label": {"en": "Circuit", "es": "Circuito", "it": "Circuito"},
    "races_in_db": {"en": "Races in DB", "es": "Carreras en BD", "it": "Gare nel DB"},
    "different_winners": {"en": "Different Winners", "es": "Ganadores diferentes", "it": "Vincitori Diversi"},
    "winning_constructors": {"en": "Winning Constructors", "es": "Constructores ganadores", "it": "Costruttori Vincitori"},
    "top_winners_riders": {"en": "Top Winners (Riders)", "es": "Más victorias (pilotos)", "it": "Più Vittorie (Piloti)"},
    "top_winners_constructors": {"en": "Top Winners (Constructors)", "es": "Más victorias (constructores)", "it": "Più Vittorie (Costruttori)"},
    "race_winners_by_year": {"en": "Race Winners by Year", "es": "Ganadores de carrera por año", "it": "Vincitori di Gara per Anno"},
    "most_podiums_circuit": {"en": "Most Podiums at this Circuit", "es": "Más podios en este circuito", "it": "Più Podi in questo Circuito"},
    "podiums_circuit_title": {"en": "Podiums at this Circuit", "es": "Podios en este circuito", "it": "Podi in questo Circuito"},
    "winning_pace_evolution": {"en": "Winning Pace Evolution", "es": "Evolución del ritmo ganador", "it": "Evoluzione Ritmo Vincente"},
    "winner_best_lap_title": {"en": "Winner's Best Lap Time by Year", "es": "Mejor vuelta del ganador por año", "it": "Miglior Giro del Vincitore per Anno"},
    "best_lap_s": {"en": "Best Lap (s)", "es": "Mejor vuelta (s)", "it": "Miglior Giro (s)"},
    "top_speed_circuit": {"en": "Top Speed at this Circuit", "es": "Velocidad máxima en este circuito", "it": "Velocità Massima in questo Circuito"},
    "max_speed_trace": {"en": "Max Speed", "es": "Velocidad máxima", "it": "Velocità Massima"},
    "avg_speed_trace": {"en": "Avg Speed", "es": "Velocidad media", "it": "Velocità Media"},
    "top_speed_evolution_title": {"en": "Top Speed Evolution (Race)", "es": "Evolución de velocidad máxima (carrera)", "it": "Evoluzione Velocità Massima (Gara)"},
    "total_points_circuit": {"en": "Total Points Scored at this Circuit", "es": "Puntos totales en este circuito", "it": "Punti Totali in questo Circuito"},
    "circuit_competitiveness": {"en": "Circuit Competitiveness", "es": "Competitividad del circuito", "it": "Competitività del Circuito"},
    "repeat_winners_pct": {"en": "Repeat Winners %", "es": "% Ganadores repetidos", "it": "% Vincitori Ripetuti"},
    "repeat_winners_help": {"en": "% of riders who have won here more than once", "es": "% de pilotos que han ganado aquí más de una vez", "it": "% dei piloti che hanno vinto qui più di una volta"},
    "different_podium_riders": {"en": "Different Podium Riders", "es": "Pilotos diferentes en podio", "it": "Piloti Diversi sul Podio"},

    # --- Pilot Rankings ---
    "pilot_rankings_header": {"en": "🏅 Pilot Rankings", "es": "🏅 Ranking de pilotos", "it": "🏅 Classifica Piloti"},
    "pilot_rankings_caption": {"en": "All-time pilot statistics across all loaded seasons in the database.", "es": "Estadísticas históricas de pilotos en todas las temporadas cargadas en la base de datos.", "it": "Statistiche storiche dei piloti in tutte le stagioni caricate nel database."},
    "rank_by": {"en": "Rank by", "es": "Ordenar por", "it": "Ordina per"},
    "ranking_championships_won": {"en": "Championships Won", "es": "Campeonatos ganados", "it": "Campionati Vinti"},
    "ranking_race_wins": {"en": "Race Wins", "es": "Victorias en carrera", "it": "Vittorie in Gara"},
    "ranking_sprint_wins": {"en": "Sprint Wins", "es": "Victorias en Sprint", "it": "Vittorie Sprint"},
    "ranking_total_wins": {"en": "Total Wins (Race + Sprint)", "es": "Victorias totales (carrera + Sprint)", "it": "Vittorie Totali (Gara + Sprint)"},
    "ranking_race_podiums": {"en": "Race Podiums", "es": "Podios en carrera", "it": "Podi in Gara"},
    "ranking_pole_positions": {"en": "Pole Positions", "es": "Pole Positions", "it": "Pole Position"},
    "ranking_total_points": {"en": "Total Points", "es": "Puntos totales", "it": "Punti Totali"},
    "ranking_points_efficiency": {"en": "Points Efficiency %", "es": "Eficiencia de puntos %", "it": "Efficienza Punti %"},
    "ranking_win_rate": {"en": "Win Rate %", "es": "Tasa de victorias %", "it": "Tasso Vittorie %"},
    "ranking_podium_rate": {"en": "Podium Rate %", "es": "Tasa de podios %", "it": "Tasso Podi %"},
    "ranking_race_starts": {"en": "Race Starts", "es": "Salidas de carrera", "it": "Partenze Gara"},
    "ranking_finish_rate": {"en": "Finish Rate %", "es": "Tasa de finalización %", "it": "Tasso Completamento %"},
    "ranking_desc_championships": {
        "en": "Titles recorded at rank one in official final standings only; no title is inferred from imported race totals.",
        "es": "Títulos registrados en la primera posición de clasificaciones finales oficiales; no se deducen de sumas parciales de carreras.",
        "it": "Titoli registrati al primo posto nelle classifiche finali ufficiali; nessun titolo viene dedotto dai totali gara importati.",
    },
    "ranking_desc_race_wins": {
        "en": "Total number of main race victories (Sunday races).",
        "es": "Número total de victorias en carreras principales (carreras del domingo).",
        "it": "Numero totale di vittorie in gara principale (gare della domenica).",
    },
    "ranking_desc_sprint_wins": {
        "en": "Total number of sprint race victories (Saturday short races, introduced in 2023).",
        "es": "Número total de victorias en sprint (carreras cortas del sábado, desde 2023).",
        "it": "Numero totale di vittorie sprint (gare corte del sabato, introdotte nel 2023).",
    },
    "ranking_desc_total_wins": {
        "en": "Combined total of main race and sprint race victories.",
        "es": "Total combinado de victorias en carrera principal y sprint.",
        "it": "Totale combinato di vittorie in gara principale e sprint.",
    },
    "ranking_desc_race_podiums": {
        "en": "Total number of top-3 finishes in main races (1st, 2nd, or 3rd).",
        "es": "Número total de top-3 en carreras principales (1º, 2º o 3º).",
        "it": "Numero totale di top-3 in gare principali (1°, 2° o 3°).",
    },
    "ranking_desc_poles": {
        "en": "Imported Q2 wins in supported formats only: MotoGP from 2013, Moto2/Moto3 from 2019. Not actual starting grids or complete historical pole totals.",
        "es": "Victorias importadas en Q2 de formatos compatibles: MotoGP desde 2013, Moto2/Moto3 desde 2019. No son parrillas reales ni totales históricos completos.",
        "it": "Vittorie Q2 importate nei formati supportati: MotoGP dal 2013, Moto2/Moto3 dal 2019. Non sono griglie effettive né totali storici completi.",
    },
    "ranking_desc_total_points": {
        "en": "Total championship points scored across all races and sprints.",
        "es": "Puntos totales de campeonato en todas las carreras y sprints.",
        "it": "Punti campionato totali in tutte le gare e sprint.",
    },
    "ranking_desc_points_efficiency": {
        "en": "Percentage of the **maximum possible points** the rider could have scored. Calculated as: actual points ÷ (races × 25 + sprints × 12) × 100. A rider who wins every race and sprint scores 100%. Minimum 10 race starts required.",
        "es": "Porcentaje de los **puntos máximos posibles** que el piloto podría haber obtenido. Calculado como: puntos reales ÷ (carreras × 25 + sprints × 12) × 100. Un piloto que gana todas las carreras y sprints obtiene 100%. Mínimo 10 salidas de carrera requeridas.",
        "it": "Percentuale dei **punti massimi possibili** che il pilota avrebbe potuto ottenere. Calcolato come: punti effettivi ÷ (gare × 25 + sprint × 12) × 100. Un pilota che vince ogni gara e sprint ottiene 100%. Minimo 10 partenze gara richieste.",
    },
    "ranking_desc_win_rate": {
        "en": "Percentage of main races won out of all main races started. Minimum 10 race starts required.",
        "es": "Porcentaje de carreras principales ganadas del total de carreras iniciadas. Mínimo 10 salidas requeridas.",
        "it": "Percentuale di gare principali vinte sul totale di gare iniziate. Minimo 10 partenze richieste.",
    },
    "ranking_desc_podium_rate": {
        "en": "Percentage of main races finished on the podium (top 3) out of all main races started. Minimum 10 race starts required.",
        "es": "Porcentaje de carreras principales terminadas en el podio (top 3) del total de carreras iniciadas. Mínimo 10 salidas requeridas.",
        "it": "Percentuale di gare principali finite sul podio (top 3) sul totale di gare iniziate. Minimo 10 partenze richieste.",
    },
    "ranking_desc_race_starts": {
        "en": "Total number of main races the rider has participated in.",
        "es": "Número total de carreras principales en las que ha participado el piloto.",
        "it": "Numero totale di gare principali a cui il pilota ha partecipato.",
    },
    "ranking_desc_finish_rate": {
        "en": "Percentage of main races where the rider crossed the finish line (not DNF/DNS). Higher = more reliable. Minimum 10 race starts required.",
        "es": "Porcentaje de carreras principales donde el piloto cruzó la línea de meta (sin DNF/DNS). Mayor = más fiable. Mínimo 10 salidas requeridas.",
        "it": "Percentuale di gare principali in cui il pilota ha tagliato il traguardo (non DNF/DNS). Più alto = più affidabile. Minimo 10 partenze richieste.",
    },
    "top_pilots_by": {"en": "Top 15 Pilots by {ranking}", "es": "Top 15 pilotos por {ranking}", "it": "Top 15 Piloti per {ranking}"},
    "leaderboards": {"en": "Leaderboards", "es": "Tablas de líderes", "it": "Classifiche"},
    "lb_championships": {"en": "**👑 Championships Won**", "es": "**👑 Campeonatos Ganados**", "it": "**👑 Campionati Vinti**"},
    "lb_championships_caption": {"en": "Rank one in recorded official final standings.", "es": "Primera posición en finales oficiales registradas.", "it": "Primo posto nelle finali ufficiali registrate."},
    "lb_race_wins": {"en": "**🏆 Most Race Wins**", "es": "**🏆 Más Victorias en Carrera**", "it": "**🏆 Più Vittorie in Gara**"},
    "lb_race_wins_caption": {"en": "Total Sunday race victories.", "es": "Victorias totales en carreras del domingo.", "it": "Vittorie totali nelle gare della domenica."},
    "lb_sprint_wins": {"en": "**⚡ Most Sprint Wins**", "es": "**⚡ Más Victorias en Sprint**", "it": "**⚡ Più Vittorie Sprint**"},
    "lb_sprint_wins_caption": {"en": "Saturday sprint race victories (from 2023).", "es": "Victorias en sprint del sábado (desde 2023).", "it": "Vittorie sprint del sabato (dal 2023)."},
    "lb_poles": {"en": "**🎯 Most Pole Positions**", "es": "**🎯 Más Pole Positions**", "it": "**🎯 Più Pole Position**"},
    "lb_poles_caption": {"en": "Imported Q2 winners in supported formats, not historical career totals.", "es": "Ganadores importados de Q2 en formatos compatibles, no totales históricos.", "it": "Vincitori Q2 importati nei formati supportati, non totali storici."},
    "lb_podiums": {"en": "**🥇 Most Race Podiums**", "es": "**🥇 Más Podios en Carrera**", "it": "**🥇 Più Podi in Gara**"},
    "lb_podiums_caption": {"en": "Top 3 finishes in main races.", "es": "Top 3 en carreras principales.", "it": "Top 3 nelle gare principali."},
    "lb_efficiency": {"en": "**💯 Best Points Efficiency**", "es": "**💯 Mejor Eficiencia de Puntos**", "it": "**💯 Migliore Efficienza Punti**"},
    "lb_efficiency_caption": {"en": "Actual points ÷ max possible points. Min 10 starts.", "es": "Puntos reales ÷ puntos máximos posibles. Mín. 10 salidas.", "it": "Punti effettivi ÷ punti massimi possibili. Min 10 partenze."},
    "lb_finish_rate": {"en": "**🔧 Best Finish Rate**", "es": "**🔧 Mejor Tasa de Finalización**", "it": "**🔧 Miglior Tasso Completamento**"},
    "lb_finish_rate_caption": {"en": "% of races finished (not DNF/DNS). Min 10 starts.", "es": "% de carreras finalizadas (sin DNF/DNS). Mín. 10 salidas.", "it": "% di gare concluse (non DNF/DNS). Min 10 partenze."},
    "complete_pilot_stats": {"en": "Complete Pilot Statistics", "es": "Estadísticas completas de pilotos", "it": "Statistiche Complete Piloti"},

    # --- Pilot Profile ---
    "pilot_profile_header": {"en": "👤 Pilot Profile", "es": "👤 Perfil del piloto", "it": "👤 Profilo Pilota"},
    "race_starts": {"en": "Race Starts", "es": "Salidas de carrera", "it": "Partenze Gara"},
    "race_wins_label": {"en": "Race Wins", "es": "Victorias en carrera", "it": "Vittorie in Gara"},
    "sprint_starts": {"en": "Sprint Starts", "es": "Salidas de Sprint", "it": "Partenze Sprint"},
    "sprint_wins_label": {"en": "Sprint Wins", "es": "Victorias en Sprint", "it": "Vittorie Sprint"},
    "points_pct": {"en": "Points %", "es": "Puntos %", "it": "Punti %"},
    "profile_seasons_teams": {
        "en": "Seasons: {seasons} · Teams: {teams} · Constructors: {constructors}",
        "es": "Temporadas: {seasons} · equipos: {teams} · constructores: {constructors}",
        "it": "Stagioni: {seasons} · Team: {teams} · Costruttori: {constructors}",
    },
    "race_finishing_positions": {"en": "Race Finishing Positions", "es": "Posiciones de llegada en carrera", "it": "Posizioni di Arrivo in Gara"},
    "race_results_title": {"en": "{pilot} — Race Results", "es": "{pilot} — Resultados de carrera", "it": "{pilot} — Risultati Gara"},
    "points_per_season": {"en": "Points per Season", "es": "Puntos por temporada", "it": "Punti per Stagione"},
    "season_points_title": {"en": "{pilot} — Season Points", "es": "{pilot} — Puntos por temporada", "it": "{pilot} — Punti per Stagione"},
    "season_statistics": {"en": "Season Statistics", "es": "Estadísticas por temporada", "it": "Statistiche per Stagione"},
    "best_lap_evolution": {"en": "Best Race Lap Time Evolution", "es": "Evolución del mejor tiempo de vuelta en carrera", "it": "Evoluzione Miglior Tempo sul Giro in Gara"},
    "race_best_laps_title": {"en": "{pilot} — Race Best Laps", "es": "{pilot} — Mejores vueltas en carrera", "it": "{pilot} — Migliori Giri in Gara"},
    "seconds_label": {"en": "Seconds", "es": "Segundos", "it": "Secondi"},
    "top_speed_trend": {"en": "Top Speed Trend", "es": "Tendencia de velocidad máxima", "it": "Tendenza Velocità Massima"},
    "race_top_speeds_title": {"en": "{pilot} — Race Top Speeds", "es": "{pilot} — Velocidades máximas en carrera", "it": "{pilot} — Velocità Massime in Gara"},
    "head_to_head": {"en": "Head-to-Head Comparison", "es": "Comparación directa", "it": "Confronto Diretto"},
    "compare_with": {"en": "Compare with", "es": "Comparar con", "it": "Confronta con"},
    "ties": {"en": "Ties", "es": "Empates", "it": "Pareggi"},
    "pilot_vs_rival_title": {"en": "{pilot} vs {rival}", "es": "{pilot} vs {rival}", "it": "{pilot} vs {rival}"},

    # --- Cross-Year ---
    "cross_year_header": {"en": "📈 Cross-Year Evolution", "es": "📈 Evolución multi-Temporada", "it": "📈 Evoluzione Multi-Stagione"},
    "cross_year_caption": {"en": "How has the selected category lineage evolved across seasons? Charts show imported records, not complete archives or inferred historical finals.", "es": "¿Cómo ha evolucionado la categoría seleccionada? Los gráficos muestran registros importados, no archivos completos ni finales históricas inferidas.", "it": "Come si è evoluta la categoria selezionata? I grafici mostrano record importati, non archivi completi né classifiche finali storiche dedotte."},
    "chart_label": {"en": "Chart", "es": "Gráfico", "it": "Grafico"},
    "cross_bar_chart_race": {"en": "Animated Bar Chart Race", "es": "Carrera de barras animada", "it": "Gara di barre animata"},
    "bar_chart_race_title": {"en": "🎬 Animated Bar Chart Race", "es": "🎬 Carrera de barras animada", "it": "🎬 Gara di barre animata"},
    "bar_chart_race_caption": {
        "en": "Watch how cumulative wins or points have evolved over the years. Press ▶ to play the animation.",
        "es": "Observa cómo las victorias o puntos acumulados han evolucionado a lo largo de los años. Pulsa ▶ para reproducir la animación.",
        "it": "Guarda come le vittorie o i punti cumulativi si sono evoluti negli anni. Premi ▶ per avviare l'animazione.",
    },
    "metric": {"en": "Metric", "es": "Métrica", "it": "Metrica"},
    "constructor_wins": {"en": "Constructor wins", "es": "Victorias por constructor", "it": "Vittorie per costruttore"},
    "constructor_points": {"en": "Constructor points", "es": "Puntos por constructor", "it": "Punti per costruttore"},
    "rider_wins": {"en": "Rider wins", "es": "Victorias por piloto", "it": "Vittorie per pilota"},
    "rider_points": {"en": "Rider points", "es": "Puntos por piloto", "it": "Punti per pilota"},
    "cumulative_total": {"en": "Cumulative total", "es": "Total acumulado", "it": "Totale cumulativo"},
    "gps_per_frame": {"en": "GPs per animation step", "es": "GPs por paso de animación", "it": "GP per passo animazione"},
    "gps_per_frame_help": {
        "en": "1 = every GP (smoothest, slowest). 20 = every 20 GPs (fastest). Default 5.",
        "es": "1 = cada GP (más suave, más lento). 20 = cada 20 GPs (más rápido). Por defecto 5.",
        "it": "1 = ogni GP (più fluido, più lento). 20 = ogni 20 GP (più veloce). Default 5.",
    },
    "cross_bump_chart": {"en": "Championship Bump Chart", "es": "Bump chart del campeonato", "it": "Bump Chart Campionato"},
    "cross_championship_concentration": {"en": "Championship Concentration", "es": "Concentración del campeonato", "it": "Concentrazione Campionato"},
    "cross_top_riders": {"en": "Top Riders Evolution", "es": "Evolución de los mejores pilotos", "it": "Evoluzione Migliori Piloti"},
    "cross_team_evolution": {"en": "Team Evolution", "es": "Evolución de equipos", "it": "Evoluzione Team"},
    "cross_constructor_evolution": {"en": "Constructor Evolution", "es": "Evolución de constructores", "it": "Evoluzione Costruttori"},
    "cross_rider_career": {"en": "Rider Career Tracker", "es": "Trayectoria del piloto", "it": "Carriera del Pilota"},
    "cross_dnf_safety": {"en": "DNF & Safety Trends", "es": "Tendencias de DNF y seguridad", "it": "Tendenze DNF e Sicurezza"},
    "cross_pole_stats": {"en": "Pole Position Stats", "es": "Estadísticas de Pole position", "it": "Statistiche Pole Position"},
    "cross_qualifying_race": {"en": "Qualifying vs Race", "es": "Clasificación vs carrera", "it": "Qualifica vs Gara"},
    "cross_race_competitiveness": {"en": "Race Competitiveness", "es": "Competitividad de las carreras", "it": "Competitività delle Gare"},
    "cross_season_dominance": {"en": "Season Dominance Index", "es": "Índice de dominancia por temporada", "it": "Indice Dominanza Stagionale"},
    "cross_nationality_trends": {"en": "Nationality Trends", "es": "Tendencias de nacionalidad", "it": "Tendenze Nazionalità"},
    "cross_circuit_pace": {"en": "Circuit Pace Evolution", "es": "Evolución del ritmo en circuito", "it": "Evoluzione Ritmo Circuito"},

    # --- Cross-Year subtitles ---
    "bump_chart_subheader": {"en": "Championship Bump Chart", "es": "Bump chart del campeonato", "it": "Bump Chart Campionato"},
    "bump_chart_caption": {
        "en": "A bump chart shows how championship positions shift after each Grand Prix. Lines crossing = overtakes in the standings. Select a season to see the full narrative.",
        "es": "Un bump chart muestra cómo cambian las posiciones del campeonato tras cada Gran Premio. Líneas que se cruzan = adelantamientos en la clasificación. Seleccione una temporada para ver la historia completa.",
        "it": "Un bump chart mostra come le posizioni del campionato cambiano dopo ogni Gran Premio. Linee che si incrociano = sorpassi in classifica. Seleziona una stagione per vedere la narrativa completa.",
    },
    "bump_chart_title": {"en": "{year} Championship — Position After Each Race", "es": "Campeonato {year} — Posición tras cada carrera", "it": "Campionato {year} — Posizione dopo Ogni Gara"},
    "championship_concentration": {"en": "Championship Concentration", "es": "Concentración del campeonato", "it": "Concentrazione Campionato"},
    "championship_concentration_caption": {
        "en": "What percentage of the **maximum possible points** did the champion and top 3 achieve? Max = 25 pts per race + 12 pts per sprint for every event entered.",
        "es": "¿Qué porcentaje de los **puntos máximos posibles** alcanzaron el campeón y el top 3? Máx = 25 pts por carrera + 12 pts por sprint por cada evento.",
        "it": "Quale percentuale dei **punti massimi possibili** hanno raggiunto il campione e la top 3? Max = 25 punti per gara + 12 punti per sprint per ogni evento.",
    },
    "top3_avg_efficiency": {"en": "Top 3 avg efficiency %", "es": "Eficiencia media top 3 %", "it": "Efficienza media top 3 %"},
    "champion_efficiency": {"en": "Champion efficiency %", "es": "Eficiencia del campeón %", "it": "Efficienza del campione %"},
    "points_efficiency_title": {"en": "Points Efficiency — % of Maximum Possible Points", "es": "Eficiencia de puntos — % de puntos máximos posibles", "it": "Efficienza Punti — % dei Punti Massimi Possibili"},
    "pct_max_possible_points": {"en": "% of Max Possible Points", "es": "% de puntos máximos posibles", "it": "% dei Punti Massimi Possibili"},

    "top_riders_evolution": {"en": "Top Riders — Season-by-Season Stats", "es": "Mejores pilotos — Estadísticas por temporada", "it": "Migliori Piloti — Statistiche per Stagione"},
    "top_riders_evolution_caption": {"en": "Wins, podiums, points, and points % for the most successful riders across all loaded seasons.", "es": "Victorias, podios, puntos y % de puntos de los pilotos más exitosos en todas las temporadas cargadas.", "it": "Vittorie, podi, punti e % punti dei piloti di maggior successo in tutte le stagioni caricate."},
    "race_wins_per_season": {"en": "Race Wins per Season", "es": "Victorias por temporada", "it": "Vittorie per Stagione"},
    "points_efficiency_pct_title": {"en": "Points Efficiency (% of maximum possible)", "es": "Eficiencia de puntos (% del máximo posible)", "it": "Efficienza Punti (% del massimo possibile)"},
    "podiums_per_season": {"en": "Podiums per Season", "es": "Podios por temporada", "it": "Podi per Stagione"},
    "career_totals": {"en": "Career Totals (top riders)", "es": "Totales de carrera (mejores pilotos)", "it": "Totali Carriera (migliori piloti)"},

    "team_evolution": {"en": "Team Evolution Across Seasons", "es": "Evolución de equipos a lo largo de las temporadas", "it": "Evoluzione Team nelle Stagioni"},
    "team_evolution_caption": {
        "en": "How have team fortunes shifted? Teams are grouped by their canonical name (e.g. 'Ducati Factory Team' includes 'Ducati Team' and 'Ducati Lenovo Team').",
        "es": "¿Cómo han cambiado los equipos? Los equipos están agrupados por su nombre canónico (p.ej. 'Ducati factory team' incluye 'ducati team' y 'ducati lenovo team').",
        "it": "Come sono cambiate le sorti dei team? I team sono raggruppati per nome canonico (es. 'Ducati Factory Team' include 'Ducati Team' e 'Ducati Lenovo Team').",
    },
    "team_total_pts_title": {"en": "Team Total Points per Season", "es": "Puntos totales de equipos por temporada", "it": "Punti Totali Team per Stagione"},
    "race_wins_by_team": {"en": "Race Wins by Team per Season", "es": "Victorias por equipo por temporada", "it": "Vittorie per Team per Stagione"},
    "podiums_by_team": {"en": "Podiums by Team per Season", "es": "Podios por equipo por temporada", "it": "Podi per Team per Stagione"},
    "alltime_team_rankings": {"en": "All-Time Team Rankings", "es": "Ranking histórico de equipos", "it": "Classifica Storica Team"},

    "constructor_evolution": {"en": "Constructor Evolution Across Seasons", "es": "Evolución de constructores a lo largo de las temporadas", "it": "Evoluzione Costruttori nelle Stagioni"},
    "constructor_avg_pts_title": {"en": "Constructor Avg Points per Rider", "es": "Media de puntos por piloto del constructor", "it": "Media Punti per Pilota Costruttore"},
    "race_wins_by_constructor": {"en": "Race Wins by Constructor per Season", "es": "Victorias por constructor por temporada", "it": "Vittorie per Costruttore per Stagione"},
    "grid_size_constructor": {"en": "Grid Size per Constructor", "es": "Tamaño de parrilla por constructor", "it": "Dimensione Griglia per Costruttore"},

    "rider_career_tracker": {"en": "Rider Career Tracker", "es": "Trayectoria del piloto", "it": "Carriera del Pilota"},
    "rider_career_caption": {"en": "Compare multiple riders' career metrics side by side across seasons.", "es": "Compare las métricas de carrera de varios pilotos lado a lado a lo largo de las temporadas.", "it": "Confronta le metriche di carriera di più piloti fianco a fianco nelle stagioni."},
    "riders_to_compare": {"en": "Riders to compare", "es": "Pilotos a comparar", "it": "Piloti da confrontare"},
    "metric_label": {"en": "Metric", "es": "Métrica", "it": "Metrica"},
    "metric_per_season": {"en": "{metric} per Season", "es": "{metric} por temporada", "it": "{metric} per Stagione"},
    "cumulative_career_comparison": {"en": "Cumulative Career Comparison", "es": "Comparación acumulada de carrera", "it": "Confronto Cumulativo Carriera"},
    "cumulative_metric_label": {"en": "Cumulative metric", "es": "Métrica acumulada", "it": "Metrica cumulativa"},
    "cumulative_title": {"en": "Cumulative {metric} Over Career", "es": "{metric} acumulados en la carrera", "it": "{metric} Cumulativi nella Carriera"},
    "total_metric": {"en": "Total {metric}", "es": "Total {metric}", "it": "Totale {metric}"},

    "qualifying_vs_race": {"en": "Qualifying vs Race Performance", "es": "Rendimiento clasificación vs carrera", "it": "Prestazioni Qualifica vs Gara"},
    "qualifying_vs_race_caption": {
        "en": "Who gains the most positions from grid to finish? And who loses the most? Negative = gained positions (finished ahead of grid), Positive = lost positions.",
        "es": "¿Quién gana más posiciones de parrilla a meta? ¿Y quién pierde más? Negativo = posiciones ganadas (terminó delante de su posición), positivo = posiciones perdidas.",
        "it": "Chi guadagna più posizioni dalla griglia al traguardo? E chi ne perde di più? Negativo = posizioni guadagnate (finito davanti alla griglia), Positivo = posizioni perse.",
    },
    "best_race_starters_title": {"en": "Best Race Starters — Avg Positions Gained (Grid → Finish)", "es": "Mejores en carrera — Media posiciones ganadas (parrilla → Meta)", "it": "Migliori in Gara — Media Posizioni Guadagnate (Griglia → Arrivo)"},
    "avg_positions_gained": {"en": "Avg Positions Gained", "es": "Media posiciones ganadas", "it": "Media Posizioni Guadagnate"},
    "positions_gained_trend": {"en": "Positions Gained Trend by Season", "es": "Tendencia de posiciones ganadas por temporada", "it": "Tendenza Posizioni Guadagnate per Stagione"},
    "avg_gained_per_season_title": {"en": "Avg Positions Gained per Season (top gainers)", "es": "Media posiciones ganadas por temporada (mejores)", "it": "Media Posizioni Guadagnate per Stagione (migliori)"},
    "avg_gained_label": {"en": "Avg Gained", "es": "Media ganadas", "it": "Media Guadagnate"},
    "grid_vs_finish": {"en": "Grid vs Finish Position (All Races)", "es": "Parrilla vs posición final (todas las carreras)", "it": "Griglia vs Posizione Finale (Tutte le Gare)"},
    "grid_vs_finish_density_title": {"en": "Grid Position vs Race Finish (density)", "es": "Posición de parrilla vs posición final (densidad)", "it": "Posizione Griglia vs Posizione Finale (densità)"},

    "dnf_safety_trends": {"en": "DNF & Safety Trends", "es": "Tendencias de DNF y seguridad", "it": "Tendenze DNF e Sicurezza"},
    "dnf_safety_caption": {"en": "How has race completion evolved? Fewer DNFs may indicate better reliability or safer racing.", "es": "¿Cómo ha evolucionado la finalización de carreras? Menos dNFs pueden indicar mejor fiabilidad o carreras más seguras.", "it": "Come si è evoluto il completamento delle gare? Meno DNF possono indicare migliore affidabilità o gare più sicure."},
    "dnf_rate_title": {"en": "Race DNF Rate per Season", "es": "Tasa de DNF por temporada", "it": "Tasso DNF per Stagione"},
    "dnf_rate_yaxis": {"en": "% of race starters who DNF", "es": "% de los que salieron que no terminaron", "it": "% dei partenti che non hanno finito"},
    "avg_dnf_per_race_title": {"en": "Average DNFs per Race", "es": "DNFs medios por carrera", "it": "DNF Medi per Gara"},
    "avg_dnf_per_race_label": {"en": "Avg DNFs/Race", "es": "Media dNFs/Carrera", "it": "Media DNF/Gara"},
    "race_outcomes_per_season": {"en": "Race Outcomes per Season", "es": "Resultados de carreras por temporada", "it": "Risultati Gare per Stagione"},

    "pole_position_trends": {"en": "Pole Position Trends", "es": "Tendencias de Pole position", "it": "Tendenze Pole Position"},
    "pole_caption": {"en": "Imported Q2 winners only: MotoGP from 2013, Moto2/Moto3 from 2019. Older formats and missing qualifiers remain unavailable; grid penalties are not inferred.", "es": "Solo ganadores importados de Q2: MotoGP desde 2013, Moto2/Moto3 desde 2019. Otros formatos y clasificaciones ausentes quedan sin valor; no se deducen sanciones.", "it": "Solo vincitori Q2 importati: MotoGP dal 2013, Moto2/Moto3 dal 2019. Formati precedenti e qualifiche mancanti restano indisponibili; nessuna penalità viene dedotta."},
    "poles_per_season_title": {"en": "Pole Positions per Season (Top Qualifiers)", "es": "Pole Positions por temporada (mejores clasificadores)", "it": "Pole Position per Stagione (Migliori Qualificatori)"},
    "poles_by_constructor_title": {"en": "Pole Positions by Constructor", "es": "Pole Positions por constructor", "it": "Pole Position per Costruttore"},
    "alltime_poles": {"en": "All-Time Pole Positions", "es": "Pole Positions históricas", "it": "Pole Position Storiche"},

    "race_competitiveness": {"en": "Race Competitiveness", "es": "Competitividad de las carreras", "it": "Competitività delle Gare"},
    "race_competitiveness_caption": {
        "en": "How close are the races? Measured by the average gap between the winner and the 2nd, 3rd, and 5th place finishers, plus how many different winners per season.",
        "es": "¿Qué tan reñidas son las carreras? Medido por la diferencia media entre el ganador y los puestos 2º, 3º y 5º, más cuántos ganadores diferentes por temporada.",
        "it": "Quanto sono combattute le gare? Misurato dal distacco medio tra il vincitore e il 2°, 3° e 5° classificato, più quanti vincitori diversi per stagione.",
    },
    "different_winners_per_season": {"en": "Number of Different Race Winners per Season", "es": "Número de ganadores diferentes por temporada", "it": "Numero di Vincitori Diversi per Stagione"},
    "avg_winner_gap_title": {"en": "Average Winner's Gap — Are Races Getting Closer?", "es": "Distancia media del ganador — ¿Las carreras son más reñidas?", "it": "Distacco Medio del Vincitore — Le Gare Sono Più Combattute?"},
    "avg_gap_s": {"en": "Avg Gap (s)", "es": "Diferencia media (s)", "it": "Distacco Medio (s)"},

    "season_dominance_index": {"en": "Season Dominance Index", "es": "Índice de dominancia por temporada", "it": "Indice Dominanza Stagionale"},
    "season_dominance_caption": {
        "en": "How dominant was the champion each season? Measured by margin over 2nd place, win rate, and percentage of races on the podium.",
        "es": "¿Qué tan dominante fue el campeón en cada temporada? Medido por el margen sobre el 2º, tasa de victorias y porcentaje de carreras en el podio.",
        "it": "Quanto è stato dominante il campione ogni stagione? Misurato dal margine sul 2° classificato, tasso vittorie e percentuale gare sul podio.",
    },
    "champion_margin_title": {"en": "Champion's Points Margin over Runner-up", "es": "Margen de puntos del campeón sobre el subcampeón", "it": "Margine Punti del Campione sul Secondo"},
    "champion_rates_title": {"en": "Champion's Win & Podium Rate per Season", "es": "Tasa de victorias y podios del campeón por temporada", "it": "Tasso Vittorie e Podi del Campione per Stagione"},

    "nationality_trends": {"en": "Nationality Trends", "es": "Tendencias de nacionalidad", "it": "Tendenze Nazionalità"},
    "nationality_trends_caption": {"en": "How has the national makeup of the grid and podium changed over the years?", "es": "¿Cómo ha cambiado la composición nacional de la parrilla y el podio a lo largo de los años?", "it": "Come è cambiata la composizione nazionale della griglia e del podio nel corso degli anni?"},
    "race_pts_by_nationality": {"en": "Race Points by Nationality", "es": "Puntos de carrera por nacionalidad", "it": "Punti Gara per Nazionalità"},
    "race_wins_by_nationality": {"en": "Race Wins by Nationality", "es": "Victorias por nacionalidad", "it": "Vittorie per Nazionalità"},
    "grid_nationality_diversity": {"en": "Grid Nationality Diversity", "es": "Diversidad de nacionalidades en la parrilla", "it": "Diversità Nazionalità in Griglia"},
    "unique_nationalities": {"en": "Unique Nationalities", "es": "Nacionalidades únicas", "it": "Nazionalità Uniche"},

    "circuit_pace_evolution": {"en": "Circuit Pace Evolution", "es": "Evolución del ritmo en circuito", "it": "Evoluzione Ritmo Circuito"},
    "circuit_pace_caption": {"en": "How have race-winning lap times evolved at each circuit across seasons?", "es": "¿Cómo han evolucionado los tiempos de vuelta ganadores en cada circuito a lo largo de las temporadas?", "it": "Come si sono evoluti i tempi sul giro vincenti in ogni circuito nelle stagioni?"},
    "circuits_multiselect": {"en": "Circuits", "es": "Circuitos", "it": "Circuiti"},
    "winner_best_lap_by_year": {"en": "Winner's Best Lap by Year", "es": "Mejor vuelta del ganador por año", "it": "Miglior Giro del Vincitore per Anno"},
    "lap_s": {"en": "Lap (s)", "es": "Vuelta (s)", "it": "Giro (s)"},
}


def get_translator(lang: str = "en"):
    """Return a translation function for the given language."""
    def t(key: str, **kwargs) -> str:
        entry = TRANSLATIONS.get(key)
        if entry is None:
            return key
        text = entry.get(lang, entry.get("en", key))
        if kwargs:
            text = text.format(**kwargs)
        return text
    return t
