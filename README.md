# serverShot_salleJaune

Serveur des numéros de tir de la salle jaune (tourne sur le Motor-Server, 10.0.1.57).

- Lit la carte NI (nidaqmx) et incrémente le numéro de tir à chaque trigger.
- Publie les événements en ZMQ (SHOOT, CONFIG, REGISTERED, HEARTBEAT, CAMERA play/stop)
  aux clients : visu (`WinOption.py`, Options > serveur) dans camera, hamamatsu2...
- Serveur TCP/IP pour LabVIEW.
- Sauvegarde la position des moteurs à chaque tir (`SauvPosition/`, fichier .txt par jour)
  en lisant la base RSAI (`moteurRSAIFDB.py`).

## Lancement
    python serverShotZMQ.py

## Configuration (propre à la machine, pas dans git)
Copier `configTir.ini.example` en `configTir.ini` puis régler :
`pathMain` (dossier des données), `shootNumber`, et les ports
(`pub_port`, `sub_port`, `rep_port`, `tcpip_port`).

## Dépendances
PyQt6, qdarkstyle, pyzmq, h5py, nidaqmx, firebird-driver

## Outils
`testLectureDF5.py` : affiche la structure d'un fichier HDF5 de positions moteurs.
