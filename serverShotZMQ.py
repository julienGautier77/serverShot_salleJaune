# -*- coding: utf-8 -*-
"""
Created on Thu Dec 15 15:23:22 2022

@author: LOA
Server To send shot number
read the Ni card and add +1 each time receive  a trig signal 

"""
#pip install  firebird-driver
# pip install zmq
from PyQt6 import QtCore
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon, QFont
from PyQt6.QtWidgets import QApplication, QLineEdit, QFileDialog, QSpacerItem, QSizePolicy
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QPushButton, QHBoxLayout, QLabel, QSpinBox, QCheckBox
import pathlib
import socket as _socket
import h5py
import time
import sys
import os
import qdarkstyle
import nidaqmx #  https://github.com/ni/nidaqmx-python
import uuid
import traceback
import zmq
import json
import ast


class SERVERGUI(QWidget):
    """
    User interface for shooting class : 
    
    """
    
    def __init__(self, parent=None):
        super(SERVERGUI, self).__init__(parent)
        
        self.p = pathlib.Path(__file__)
        self.sepa = os.sep
        pathini = str(self.p.parent) + self.sepa + 'configTir.ini'
        self.confTir = QtCore.QSettings(pathini, QtCore.QSettings.Format.IniFormat) 
        self.pub_port = int(self.confTir.value('TIR'+"/pub_port")) # Pour publier les événements
        self.sub_port = int(self.confTir.value('TIR'+"/sub_port"))  # pour ecouter les clients
        self.rep_port = int(self.confTir.value('TIR'+"/rep_port"))  # pour reponde au request des clients
        self.tcpip_port = int(self.confTir.value('TIR'+"/tcpip_port")) # pour dialoguer en TCPIP (labview)
        self.setStyleSheet(qdarkstyle.load_stylesheet(qt_api='pyqt6'))
        
        hostname = _socket.gethostname()
        self.IPAddr = _socket.gethostbyname(hostname)
        
        # racks et moteurs : demandes au serveur moteurs (serveurMoteurZMQ), plus de base Firebird
        # adresse modifiable dans configTir.ini (TIR/motor_server)
        self.motorServerAddr = str(self.confTir.value('TIR'+"/motor_server", 'tcp://localhost:5555'))
        self.motorSocket = None
        # racks decoches par defaut (ip separees par des virgules) : TIR/racks_decoches
        # Compresseur_12a (10.0.3.30) : sa 3e connexion Modbus est prise par un autre programme
        dec = self.confTir.value('TIR'+"/racks_decoches", '10.0.3.30')
        if isinstance(dec, str):
            dec = dec.split(',')
        self.racksDecoches = [str(d).strip() for d in dec if str(d).strip()]
        self.initRacks()
        print(self.nbMotorRack)
        

        self.setup()
        self.actionButton()
        self.setWindowTitle('Shot number Server ')
        self.icon = str(self.p.parent) + self.sepa + 'icons' + self.sepa
        self.setWindowIcon(QIcon(self.icon + 'LOA.png'))
        
        # start server ZMQ
        self.ser = ZMQSERVER(self)
        self.ser.start()

        # serveur start TCP/IP
        self.serTCP = TCPIPServer(parent=self)
        self.serTCP.start()
        self.serTCP.signalServerTCPIPThread.connect(self.UpdateListClientTCPIP)

        # start daq from NI ( to collect trigger) 
        self.daq = NIDAQ(self)
        self.daq.TRIGSHOOT.connect(self.ChangeTrig)
        self.daq.setZero()
        self.daq.start()

        foldername = time.strftime("%Y_%m_%d")  # Save in a new folder with the time as namefile
        filename = 'SauvegardeMot' + time.strftime("%Y_%m_%d")
        print('Backup motor position file created : ', foldername)

        pathAutoSave = str(self.p.parent)+self.sepa+'SauvPosition'
        
        folder = pathAutoSave + self. sepa + foldername
        # print("folder '%s' " %folder)
        if not os.path.isdir(folder):
            os.mkdir(folder)
        self.fichier = folder + self.sepa + filename + '.txt'

    def setup(self):
        
        vbox1 = QVBoxLayout()
        hbox1 = QHBoxLayout()
        label = QLabel('Shoot Server')
        label.setStyleSheet("color: green; font-weight: bold;")
        label.setFont(QFont("Arial", 15))
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hbox1.addWidget(label)
        vbox1.addLayout(hbox1)

        self.pathBoxMain = QLineEdit(self.confTir.value('TIR'+"/pathMain"))
        self.buttonPathMain = QPushButton('Path : ')
        hbox = QHBoxLayout()
        hbox.addWidget(self.buttonPathMain)
        hbox.addWidget(self.pathBoxMain)
        vbox1.addLayout(hbox)

        hbox0 = QHBoxLayout()
        labelIP = QLabel()
        labelIP.setText(f'IP : {self.IPAddr}')
        labelPort = QLabel(f"Port PUB : {self.pub_port}   Port SUB : {self.sub_port}   Port REQ : {self.rep_port}   Port TCPIP : {self.tcpip_port}")
        labelIP.setStyleSheet("color: green; font-weight: bold;")
        labelPort.setStyleSheet("color: green; font-weight: bold;")
        hbox0.addWidget(labelIP)
        hbox0.addWidget(labelPort)
        vbox1.addLayout(hbox0)
        hbox2 = QHBoxLayout()
        labelNbShoot = QLabel('Actual Shot Number : ')
        labelNbShoot.setStyleSheet('color : red;')
        labelNbShoot.setFont(QFont("Arial", 24))
        self.nbShoot = QSpinBox()
        self.nbShoot.setFont(QFont("Arial", 26))
        self.nbShoot.setStyleSheet('color : red;')
        self.nbShoot.setMaximum(100000)
        self.nbShoot.setValue(int(self.confTir.value('TIR'+"/shootNumber")))
        # self.nbShoot.editingFinished.connect(self.nbShootEdit)
        self.nbShoot.valueChanged.connect(self.nbShootEdit)
        hbox2.addWidget(labelNbShoot)
        hbox2.addWidget(self.nbShoot)  
        vbox1.addLayout(hbox2)
        hbox_tcpip = QHBoxLayout()
        Qlabel_listClientTitle = QLabel('Client list TCPIP connected : ')
        hbox_tcpip.addWidget(Qlabel_listClientTitle)
        self.Qlabel_listClient = QLabel()
        hbox_tcpip.addWidget(self.Qlabel_listClient)
        vbox1.addLayout(hbox_tcpip)

        hbox3 = QHBoxLayout()
        
        vbox1.addLayout(hbox3)
        self.old_value = self.nbShoot.value()
        self.nbShootTri = self.nbShoot.value() - 1 
        # sav moteurs
        self.vbox = QVBoxLayout()
        hboxRack = QVBoxLayout()
        LabelRack = QLabel('     Rack NAME to save : ')
        hboxRack.addWidget(LabelRack)
        self.box = []
        i = 0 
        for name in self.rackName: # create QCheckbox for each rack
            self.box.append(checkBox(name=str(name), ip=self.listRack[i], parent=self))
            if self.listRack[i] in self.racksDecoches:
                self.box[i].setChecked(False)
            hboxRack.addWidget(self.box[i])
            i+=1

        self.vbox.addLayout(hboxRack)
        self.vCamBox = QVBoxLayout()
        HCamlayoutLabel = QHBoxLayout()
        labelcam = QLabel(' Camera connected :')
        labelcam.setStyleSheet('color : green;')
        HCamlayoutLabel.addWidget(labelcam)
        self.autoSave = QCheckBox('autoSave')
        HCamlayoutLabel.addWidget(self.autoSave)
        # Play / Stop : met en acquisition (ou arrete) les cameras cochees "select"
        self.playButton = QPushButton('▶ Play')
        self.playButton.setStyleSheet('background-color: green; color: white; font-weight: bold;')
        self.stopButton = QPushButton('■ Stop')
        self.stopButton.setStyleSheet('background-color: #d32f2f; color: white; font-weight: bold;')
        HCamlayoutLabel.addWidget(self.playButton)
        HCamlayoutLabel.addWidget(self.stopButton)
        self.vCamBox.addLayout(HCamlayoutLabel)
        spacer0 = QSpacerItem(20, 50, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)
        vbox1.addSpacerItem(spacer0)
        widgetCam = QWidget()
        widgetCam.setLayout(self.vCamBox)
        rgbcolor_gray = 'rgb(0,48,57)'
        widgetCam.setStyleSheet("background-color:%s" % rgbcolor_gray)
        vbox1.addWidget(widgetCam)
        self.butt = QPushButton('Test Trig')
        self.vbox.addWidget(self.butt)
        self.labelTemps = QLabel('Derniere sauvegarde des positions : -')
        self.vbox.addWidget(self.labelTemps)
        spacer = QSpacerItem(20, 50, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)
        vbox1.addSpacerItem(spacer)
        vbox1.addLayout(self.vbox)
        self.setLayout(vbox1)
       
    def actionButton(self):
        # for b in self.box:
        #     b.stateChanged.connect(self.clik)

        self.butt.clicked.connect(self.Action)
        self.buttonPathMain.clicked.connect(self.PathButtonChanged)
        self.pathBoxMain.editingFinished.connect(self.pathBoxChanged)
        self.nbShoot.valueChanged.connect(self.nbShootChanged)
        self.autoSave.stateChanged.connect(self.autoSaveButtonChanged)
        self.playButton.clicked.connect(lambda: self.ser.publish_camera_command('play'))
        self.stopButton.clicked.connect(lambda: self.ser.publish_camera_command('stop'))

    def _motorSocketOpen(self):
        if self.motorSocket is None:
            self.motorSocket = zmq.Context.instance().socket(zmq.DEALER)
            self.motorSocket.setsockopt(zmq.IDENTITY, f"serverShot-{uuid.uuid4().hex[:8]}".encode())
            self.motorSocket.setsockopt(zmq.RCVTIMEO, 5000)
            self.motorSocket.setsockopt(zmq.SNDTIMEO, 2000)
            self.motorSocket.setsockopt(zmq.LINGER, 0)
            self.motorSocket.connect(self.motorServerAddr)
        return self.motorSocket

    def _motorSocketReset(self):
        if self.motorSocket is not None:
            self.motorSocket.close()
            self.motorSocket = None

    def _motorAsk(self, listMsg):
        """envoie les messages au serveur moteurs et renvoie les reponses (meme ordre d'envoi non garanti)"""
        sock = self._motorSocketOpen()
        for m in listMsg:
            sock.send(b'', zmq.SNDMORE)
            sock.send_string(m)
        reps = []
        for _ in listMsg:
            sock.recv()  # trame vide
            reps.append(sock.recv_string())
        return reps

    def initRacks(self):
        """liste des racks, noms des racks et des moteurs, demandes au serveur moteurs
        (on attend qu'il reponde : il peut demarrer en meme temps que ce programme)"""
        self.listRack = []
        self.rackName = []
        self.nbMotorRack = []
        self.listMotor = []
        for essai in range(30):
            try:
                self.listRack = [str(ip) for ip in ast.literal_eval(self._motorAsk(['listRack'])[0].strip())]
                break
            except Exception as e:
                print('serveur moteurs ' + self.motorServerAddr + ' : pas de reponse (' + str(e) + ')')
                self._motorSocketReset()
        positions = self.positionsRacks(self.listRack)
        for ip in self.listRack:
            listPosi, listName, rack = positions.get(ip, ([], [], ip))
            self.rackName.append(rack)
            self.nbMotorRack.append(len(listName))
            self.listMotor.append(listName)

    def positionsRacks(self, listIp):
        '''Positions de tous les moteurs des racks listIp.
        Un seul message "<ip>, allposition" par rack au serveur moteurs, qui lit tout le rack
        en une trame Modbus (fonction RSAI 0x51). Plus de base Firebird.
        Retourne {ip: (listPosi, listNameMotor, rackName)} ; position = pas * step.
        Un rack absent du resultat : pas de reponse du serveur moteurs.
        '''
        result = {}
        if not listIp:
            return result
        try:
            for txt in self._motorAsk([f"{ip}, allposition" for ip in listIp]):
                try:
                    rep = json.loads(txt)
                except ValueError:
                    print('serveur moteurs, reponse allposition : ' + txt.strip())
                    continue
                listPosi = [p * st for p, st in zip(rep['pos'], rep['step'])]
                listName = list(rep['nom'])
                if len(listName) != len(listPosi):
                    listName = ['M' + str(i + 1) for i in range(len(listPosi))]
                if rep.get('connexion', 3) != 3:
                    print(f"rack {rep['ip']} non connecte au serveur moteurs (etat {rep.get('connexion')})")
                result[rep['ip']] = (listPosi, listName, rep['rack'])
        except Exception as e:
            print('serveur moteurs : pas de reponse allposition (' + str(e) + ')')
            self._motorSocketReset()
        return result

    def clik(self):
        print('click')
        sender = QtCore.QObject.sender(self)
        print(str(sender.objectName()))
    
    def Action(self):
        self.shotTime = time.strftime("%Y%m%d_%H%M%S")
        self.nbShoot.setValue(int(self.old_value+1))  # le tri a eu lieu  on +1 le tir
        self.savePostionMotor()

    def ChangeTrig(self, trigShot):

        print('receive new trig')
        self.shotTime = time.strftime("%Y%m%d_%H%M%S")
        # self.NIShoot.setValue(trigShot)
        self.old_value = self.nbShoot.value()  # self.old_value numero du tir en cours
        # on envoi a la camera old_value c'est a dire le tir en cour (le trig arrive 100ms avant le tir et la camera prend du tps a lire)
        self.nbShoot.setValue(int(self.old_value+1))  # le tri a eu lieu  on +1 le tir 
        self.nbShootTrig = self.nbShootTri + 1
        self.confTir.setValue('TIR'+"/shootNumber", int(self.old_value+1))
        self.savePostionMotor()

    def savePostionMotor(self):   # save motor postion 
        t0 = time.time()
        tLec = time.time()
        positions = self.positionsRacks([b.ip for b in self.box if b.isChecked()])
        tLec = time.time() - tLec
        pathMain = self.pathBoxMain.text()
        pathSecours = str(self.p.parent) + self.sepa + 'SauvPosition'
        erreur = ''
        try:
            self.ecritPositions(pathMain, positions)
        except Exception as e:
            # dossier principal inaccessible (disque reseau absent...) : on ecrit en local pour ne pas perdre le tir
            erreur = f'{pathMain} inaccessible ({e})'
            traceback.print_exc()
            try:
                self.ecritPositions(pathSecours, positions)
                erreur += f' -> positions sauvees dans {pathSecours}'
            except Exception as e2:
                erreur += f' ; secours impossible ({e2}) : POSITIONS NON SAUVEES'
                traceback.print_exc()
        dt = time.time() - t0
        print(f'positions moteurs : lecture {tLec * 1000:.0f} ms, lecture + ecriture {dt * 1000:.0f} ms')
        try:
            if erreur:
                self.labelTemps.setStyleSheet('color: white; background-color: #d32f2f; font-weight: bold;')
                self.labelTemps.setText(f'Tir {self.old_value} : {erreur}')
            else:
                self.labelTemps.setStyleSheet('')
                self.labelTemps.setText(f'Derniere sauvegarde des positions (tir {self.old_value}) : lecture {tLec * 1000:.0f} ms, '
                                        f'lecture + ecriture {dt * 1000:.0f} ms')
        except Exception:
            pass

    def ecritPositions(self, pathMain, positions):
        """ecrit les positions du tir self.old_value dans <pathMain>/<date>/MotorsPosition_<date>.txt et .hdf5"""
        foldernameMot = time.strftime("%Y_%m_%d")  # Save in a new folder with the time as namefile
        folderMot = pathMain + '/' + foldernameMot
        print("folder '%s' " % folderMot)
        os.makedirs(folderMot, exist_ok=True)
        filenameMot = 'MotorsPosition_' + time.strftime("%Y_%m_%d")
        self.fichier = folderMot + self.sepa + filenameMot + '.txt'
        fichierHDF5 = folderMot + self.sepa + filenameMot + '.hdf5'
        positions = dict(positions)
        with open(self.fichier, "a") as f:
            date = time.strftime("%Y/%m/%d @ %H:%M:%S")
            f.write('Shoot number : '+str(self.old_value) + ' done the ' + date + "\n")
            f.write("Position Motors :" + "\n")
            for b in self.box:
                if b.isChecked() and b.ip not in positions:
                    positions[b.ip] = ([], [], b.name)
                    f.write('Rack: ' + str(b.name) + "  " + str(b.ip) + " : pas de reponse du serveur moteurs\n")

            # Ouvrir/créer le fichier HDF5
            with h5py.File(fichierHDF5, 'a') as hdf_file:
                # Créer un groupe pour ce tir avec timestamp
                timestamp = time.strftime("%Y/%m/%d @ %H:%M:%S")
                group_name = f"Shoot_{self.old_value}_{time.strftime('%H%M%S')}"
                shoot_group = hdf_file.create_group(group_name)

                # Sauvegarder les métadonnées
                shoot_group.attrs['shoot_number'] = int(self.old_value)
                shoot_group.attrs['timestamp'] = timestamp
                shoot_group.attrs['date'] = time.strftime("%Y/%m/%d @ %H:%M:%S")

                # Sauvegarder les positions des moteurs hdf5 
                for b in self.box:
                    if b.isChecked():
                        listPosi, listNameMotor, rack_name = positions[b.ip]

                        # Créer un sous-groupe pour ce rack
                        rack_group = shoot_group.create_group(f"Rack_{rack_name}")
                        rack_group.attrs['ip'] = b.ip
                        if not listPosi:
                            rack_group.attrs['erreur'] = 'pas de reponse du serveur moteurs'

                        # Sauvegarder chaque moteur
                        for i, (mot, pos) in enumerate(zip(listNameMotor, listPosi)):
                            motor_dataset = rack_group.create_dataset(
                                f"motor_{i}_{mot}", 
                                data=pos
                            )
                            motor_dataset.attrs['name'] = mot
                            motor_dataset.attrs['position'] = pos

            for b in self.box:
                if b.isChecked():
                    listPosi, listNameMotor, rack_name = positions[b.ip]
                    f.write('Rack: ' + str(rack_name) + "  " + str(b.ip)+ "\n" )
                    for mot, pos in zip(listNameMotor, listPosi):
                        f.write(str(mot) + ' : ' + str(pos) + "\n")
                    f.write(' ' + "\n")
            f.write('' + "\n")

    def PathButtonChanged(self):
        self.pathMain = str(QFileDialog.getExistingDirectory())
        self.pathBoxMain.setText(self.pathMain)
        self.confTir.setValue('TIR' + '/pathMain', self.pathMain)
        self.ser.update_all_client_paths(base_path=self.pathMain)

    def nbShootChanged(self):
        print('nex shoot')
        self.ser.publish_shoot_event(self.old_value)

    def pathBoxChanged(self):
        # chemin tape a la main dans le champ Path
        self.pathMain = self.pathBoxMain.text()
        self.confTir.setValue('TIR'+'/pathMain', self.pathMain)
        try:
            self.ser.update_all_client_paths(base_path=self.pathMain)
        except Exception as e:
            print('path clients :', e)

    def nbShootEdit(self):
        self.old_value = self.nbShoot.value()
        self.confTir.setValue('TIR'+"/shootNumber",int(self.old_value+1))
        self.nbShootTri = self.nbShoot.value() - 1

    def autoSaveButtonChanged(self):
        self.ser.update_all_client_autosave(autosave=self.autoSave.isChecked())

    # def shootAct(self):
    #     print('shoot')
    #     self.ChangeTrig(1)

    def UpdateListClientTCPIP(self, clientlist):
        print('update client list TCPIP', clientlist)
        print('number of client TCPIP connected : ', len(clientlist))
        # Convertir le dict en string lisible
        if len(clientlist) == 0:
            text = "Aucun client connecté"
        else:
            text = f"Clients connectés ({len(clientlist)}):\n"
            for client_id, address in clientlist.items():
                # Afficher seulement l'adresse IP et le port
                text += f"  • {address[0]}:{address[1]}\n"
        
        self.Qlabel_listClient.setText(text)

    def closeEvent(self, event):
        """ when closing the window
        """
        self.ser.stopThread()
        self._motorSocketReset()
        self.daq.stopThread()
        self.serTCP.stopThread()
        time.sleep(2)
        event.accept()


class ZMQSERVER(QtCore.QThread):
    '''
    Serveur ZMQ 100% événementiel
    - PUB socket (5009): Publie SHOOT, CONFIG, REGISTERED
    - SUB socket (5010): Écoute REGISTER, UNREGISTER des clients
    '''
    
    def __init__(self, parent=None):
        super(ZMQSERVER, self).__init__(parent)
        self.parent = parent
        self.pub_port = self.parent.pub_port  # Pour publier les événements
        self.sub_port = self.parent.sub_port  # Pour écouter les clients
        self.rep_port = self.parent.rep_port  # Pour répondre aux requêtes des clients
        
        self.client_widget = {}
        self.isRunning = True
        
        # Heartbeat settings : on envoie au client un heartbeat 
        self.heartbeat_interval = 5.0  # Envoyer heartbeat toutes les 5 secondes
        self.last_heartbeat = time.time()

        # Suivi heratbeats clients
        self.client_last_seen={}
        self.client_timeout = 30

        # Create ZMQ context
        self.context = zmq.Context()
        
        # PUB socket pour publier les événements
        self.pub_socket = self.context.socket(zmq.PUB)
        self.pub_socket.bind(f"tcp://*:{self.pub_port}")
        
        # SUB socket pour écouter les clients
        self.sub_socket = self.context.socket(zmq.SUB)
        self.sub_socket.bind(f"tcp://*:{self.sub_port}")
        self.sub_socket.setsockopt_string(zmq.SUBSCRIBE, "REGISTER")
        self.sub_socket.setsockopt_string(zmq.SUBSCRIBE, "UNREGISTER")
        self.sub_socket.setsockopt_string(zmq.SUBSCRIBE,"CLIENT_HEARTBEAT")
        
        print(f'ZMQ PUB server ready on port {self.pub_port}')
        print(f'ZMQ SUB server ready on port {self.sub_port}')
        # REP socket pour répondre aux requêtes
        self.rep_socket = self.context.socket(zmq.REP)
        self.rep_socket.bind(f"tcp://*:{self.rep_port}")

    def run(self):
        """Boucle principale - Écouter les enregistrements clients"""
        print('Start listening (ZMQ)')
        
        poller = zmq.Poller()
        poller.register(self.sub_socket, zmq.POLLIN)
        poller.register(self.rep_socket, zmq.POLLIN)
        try:
            while self.isRunning:
                time.sleep(0.01)
                socks = dict(poller.poll(1000))  # 1 second timeout
                
                if self.sub_socket in socks and socks[self.sub_socket] == zmq.POLLIN:
                    try:
                        # Recevoir l'événement client
                        topic = self.sub_socket.recv_string()
                        event = self.sub_socket.recv_json()
                        
                        if topic == "REGISTER":
                            self._handle_client_register(event)
                        elif topic == "UNREGISTER":
                            self._handle_client_unregister(event)
                        elif topic == "CLIENT_HEARTBEAT":
                            self._handel_client_heartbeat(event)
                        
                    except Exception as e:
                        print(f'Error processing client event: {e}')
                        import traceback
                        traceback.print_exc()
                
                # Gérer les requêtes REP (GET_SHOOT_NUMBER)
                if self.rep_socket in socks and socks[self.rep_socket] == zmq.POLLIN:
                    print('client  request ')
                    try:
                        request = self.rep_socket.recv_string()
                        print('request : ', request)
                        if request == 'shot:':
                            # Répondre avec le numéro de tir actuel
                            response = {
                                'shoot_number': self.parent.old_value,
                                'timestamp': time.time()
                            }
                            self.rep_socket.send_string(str(self.parent.old_value))
                            print(f"Responded to shot request: # {self.parent.old_value}")
                        else:
                            # Requête inconnue
                            self.rep_socket.send_json({'error': 'Unknown request type'})
                    
                    except Exception as e:
                        print(f'Error processing REP request: {e}')
                        import traceback
                        traceback.print_exc()
                        # Envoyer une réponse d'erreur pour ne pas bloquer le client
                        try:
                            self.rep_socket.send_json({'error': str(e)})
                        except:
                            pass
                now = time.time()
                if now - self.last_heartbeat >= self.heartbeat_interval: # on envoie au client un hearbeat du serveur 
                    # print('Sending HEARTBEAT', now - self.last_heartbeat )
                    self.pub_socket.send_string("HEARTBEAT", zmq.SNDMORE)
                    self.pub_socket.send_json({"timestamp": now})
                    self.last_heartbeat = now
                
                self._check_client_timeouts(now) # verifier client inactifs (beatheart client)

        except Exception as e:
            print(f'Exception in ZMQ server: {e}')
        finally:
            self.sub_socket.close()
            self.pub_socket.close()
            self.context.term()

    def _handel_client_heartbeat(self,event):
        #print('nouveau heat beat du client')
        # enregistrement hearbeat nouveau client"
        client_id = event.get('client_id')
        if client_id:
            self.client_last_seen[client_id] = time.time()

    def _check_client_timeouts(self,curent_time):
        # verifie quels client n'a pas envoyer de heratbeat
        for client_id, last_seen in list(self.client_last_seen.items()):
            if curent_time - last_seen > self.client_timeout:
                self.client_last_seen.pop(client_id, None)
                print('client deconnecté', client_id)
                # les widgets se suppriment dans le thread de la fenetre (Qt), pas dans ce thread
                QtCore.QMetaObject.invokeMethod(
                    self,
                    '_remove_client_ui',
                    QtCore.Qt.ConnectionType.QueuedConnection,
                    QtCore.Q_ARG(str, client_id)
                )

            # QtCore.QTimer.singleShot(1000, lambda cid=client_id: self._remove_client_ui(cid))

    def _handle_client_register(self, event):
        """Gérer l'enregistrement d'un nouveau client"""
        client_id = event.get('client_id')
        name_visu = event.get('name', 'Unknown')
        
        print(f'New client registering: {name_visu} ({client_id})')
        self.client_last_seen[client_id] = time.time()
        # Créer l'interface utilisateur
        QtCore.QMetaObject.invokeMethod(
            self,
            '_create_client_ui',
            QtCore.Qt.ConnectionType.QueuedConnection,
            QtCore.Q_ARG(str, client_id),
            QtCore.Q_ARG(str, name_visu)
        )
        
        # Envoyer la confirmation avec la config initiale
        # (petite pause pour que l'UI soit créée)
        time.sleep(0.1)
        self._send_registration_confirmation(client_id)
    
    def _send_registration_confirmation(self, client_id):
        """Envoyer la confirmation d'enregistrement avec config initiale"""
        if client_id in self.client_widget:
            label, checkbox, Hcam, pathBox, buttonPath = self.client_widget[client_id]
            
            confirmation = {
                'client_id': client_id,
                'status': 'ok',
                'path': pathBox.text(),
                'autosave': checkbox.isChecked() and self.parent.autoSave.isChecked()
            }
            
            self.pub_socket.send_string("REGISTERED", zmq.SNDMORE)
            self.pub_socket.send_json(confirmation)
            print(f"Sent registration confirmation to {client_id}")
            self.publish_shoot_event(self.parent.old_value) # maj tir actuel
    
    def _handle_client_unregister(self, event):
        """Gérer la déconnexion d'un client"""
        client_id = event.get('client_id')
        name = event.get('name', 'Unknown')
        
        print(f'Client unregistering: {name} ({client_id})')
        self.client_last_seen.pop(client_id,None)
        if client_id in self.client_widget:
            QtCore.QMetaObject.invokeMethod(
                self,
                '_remove_client_ui',
                QtCore.Qt.ConnectionType.QueuedConnection,
                QtCore.Q_ARG(str, client_id)
            )
    
    @QtCore.pyqtSlot(str, str)
    def _create_client_ui(self, client_id, name_visu):
        """Créer l'interface utilisateur pour le client"""
        
        Hcam = QHBoxLayout()
        label = QLabel(name_visu)
        label.setStyleSheet("background-color : green;")
        
        # Setup folder
        foldername = time.strftime("%Y_%m_%d")
        pathMain = self.parent.pathBoxMain.text()
        # print('client path,', pathMain)
        folder = os.path.join(pathMain, foldername, name_visu)
        os.makedirs(folder, exist_ok=True)
        
        pathBox = QLineEdit(folder)
        buttonPath = QPushButton('Path : ')
        self.pathBox = pathBox
        # Quand le path change, envoyer un événement CONFIG
        buttonPath.clicked.connect(lambda: self.path_changed(buttonPath, pathBox, client_id))
        
        checkbox = QCheckBox('select')
        checkbox.setChecked(True)
        
        # Quand le checkbox change, envoyer un événement CONFIG
        #checkbox.stateChanged.connect(lambda: self._autosave_changed(checkbox, client_id))
        
        self.client_widget[client_id] = (label, checkbox, Hcam, pathBox, buttonPath)
        
        Hcam.addWidget(label)
        Hcam.addWidget(buttonPath)
        Hcam.addWidget(pathBox)
        Hcam.addWidget(checkbox)
        self.parent.vCamBox.addLayout(Hcam)
    
    def path_changed(self, button, pathBox, client_id):
        """Gérer le changement de path dans le widget client"""
        
        pathAutoSave = str(QFileDialog.getExistingDirectory())
        if pathAutoSave:
            pathBox.setText(pathAutoSave)
            
            # Publier l'événement CONFIG pour ce client
            self.publish_config_update(client_id, path=pathAutoSave)

    def update_all_client_paths(self, base_path=None):
        """
        Mettre à jour les paths de tous les clients quand le path principal change
        Cette méthode est appelée depuis SERVERGUI quand pathBoxMain change
        """
        foldername = time.strftime("%Y_%m_%d")
        
        for client_id, widgets in self.client_widget.items():
            label, checkbox, Hcam, pathBox, buttonPath = widgets
            camera_name = label.text()
            
            # Créer le nouveau path pour ce client
            new_path = os.path.join(base_path, foldername, camera_name)
            
            # Créer le dossier s'il n'existe pas
            os.makedirs(new_path, exist_ok=True)
            
            # Mettre à jour l'UI
            pathBox.setText(new_path)
            
            # Publier l'événement CONFIG pour ce client
            self.publish_config_update(client_id, path=new_path)
        
        print(f"Updated all client paths based on: {base_path}")

    def update_all_client_autosave(self, autosave=False):

        """Gérer le changement d'autosave"""
        # print('update all client autosave', autosave)
        for client_id, widgets in self.client_widget.items():
            label, checkbox, Hcam, pathBox, buttonPath = widgets
            if checkbox.isChecked():  # Publier l'événement CONFIG pour ce client
                self.publish_config_update(client_id, autosave=autosave)
    
    @QtCore.pyqtSlot(str)
    def _remove_client_ui(self, client_id):
        """Supprimer l'interface utilisateur du client"""
        
        if client_id in self.client_widget:
            label, checkbox, Hcam, pathBox, buttonPath = self.client_widget.pop(client_id)
            label.deleteLater()
            checkbox.deleteLater()
            pathBox.deleteLater()
            buttonPath.deleteLater()
            self.parent.vCamBox.removeItem(Hcam)
            Hcam.deleteLater()
    
    def publish_shoot_event(self, shoot_number):
        """
        Publier un événement de tir 
        """
        event = {
            'number': shoot_number,
            'timestamp': time.strftime("%Y%m%d_%H%M%S")
        }
        
        # Publier sur le topic SHOOT
        self.pub_socket.send_string("SHOOT", zmq.SNDMORE)
        self.pub_socket.send_json(event)
        
        print(f"📡 Published SHOOT event: #{shoot_number}")
    
    def publish_config_update(self, client_id=None, path=None, autosave=None):
        """
        Publier un événement de mise à jour de configuration (path/autosave)
        Si client_id est None, envoie à tous les clients
        """
        event = {
            'timestamp': time.time()
        }
        
        if client_id:
            event['client_id'] = client_id
        
        if path is not None:
            event['path'] = path
        
        if autosave is not None:
            event['autosave'] = autosave
        
        # Publier sur le topic CONFIG
        self.pub_socket.send_string("CONFIG", zmq.SNDMORE)
        self.pub_socket.send_json(event)
        
        print(f"Published CONFIG update: {event}")

    def publish_camera_command(self, action):
        """
        Publier un ordre camera ('play' ou 'stop') sur le topic CAMERA,
        a chaque client coche "select". Le client visu (WinOption) clique
        alors sur le bouton play/stop de sa camera.
        Les anciens clients ne sont pas abonnes a CAMERA : ils l'ignorent.
        """
        for client_id, widgets in list(self.client_widget.items()):
            label, checkbox, Hcam, pathBox, buttonPath = widgets
            if checkbox.isChecked():
                event = {
                    'client_id': client_id,
                    'action': action,
                    'timestamp': time.time()
                }
                self.pub_socket.send_string("CAMERA", zmq.SNDMORE)
                self.pub_socket.send_json(event)
                print(f"Published CAMERA {action} to {label.text()}")

    def stopThread(self):
        """Arrêter le serveur"""
        print('Closing ZMQ server')
        self.isRunning = False
        time.sleep(0.5)
        print('ZMQ server stopped')


class NIDAQ(QtCore.QThread) : 
    TRIGSHOOT = QtCore.pyqtSignal(int)

    def __init__(self, parent=None):
        super(NIDAQ, self).__init__(parent)
        self.parent = parent
        self.stop = False
       
    def run(self):
        a = 0
        with nidaqmx.Task() as task:
            task.ci_channels.add_ci_count_edges_chan("Dev1/ctr0", edge=nidaqmx.constants.Edge.FALLING)
            task.start()
            while True:
                if self.stop is True:
                    break
                else:
                    time.sleep(0.01)
                    b = task.read()
                    # print('daq nb',b)
                    if b != a:
                        a = b
                        self.TRIGSHOOT.emit(a)

    def stopThread(self):
        self.stop = True
        time.sleep(0.1)
        self.terminate()

    def setZero(self):
        #   with nidaqmx.Task() as task:
        print('set daq to zero')


class checkBox(QCheckBox):
    # homemade QCheckBox

    def __init__(self, name='test', ip='', parent=None):
        super(checkBox, self).__init__()
        self.parent = parent
        self.ip = ip
        self.name = name
        self.setText(self.name+' ( ' + self.ip + ')')
        self.setObjectName(self.ip)
        self.setChecked(True)


###### 2 eme serveur en TCPIP pour les clients non ZMQ (ex labview)!

class TCPIPServer(QtCore.QThread):
    '''Server class with multi clients

    '''
    signalServerTCPIPThread = QtCore.pyqtSignal(object)

    def __init__(self, parent=None):
        
        super(TCPIPServer, self).__init__(parent)
        self.parent = parent
        hostname = _socket.gethostname()
        self.IPAddr = _socket.gethostbyname(hostname)
        self.serverHost = self.IPAddr
        self.serverPort = self.parent.tcpip_port
        print('server TCPIP port', self.serverPort, self.serverHost)
        self.clientList = dict()
        self.client_widget = {}
        self.serversocket = _socket.socket(_socket.AF_INET, _socket.SOCK_STREAM)      # create socket
        try :
            self.serversocket.bind((self.serverHost, self.serverPort))
            self.isConnected = True
            print('server shot TCPI ready')
        except :
            print('error connection server')
            self.isConnected = False
       
        self.listClient = []
        self.clientsConnectedSocket = []
        self.clients_ids = []

    def run(self):  #run
        print('start lisenning')

        try:
            while self.isConnected:
                print('thread server TCPIP en cours')
                self.serversocket.listen(20)
                client_socket, client_adress = self.serversocket.accept()
                print('new client connected TCPIP from ', client_adress)
                client_thread = CLIENTTHREAD(client_socket,client_adress,parent=self)
                client_thread.signalClientThread_TCPIP.connect(self.signalFromClient)
                self.listClient.append(client_thread)
                client_thread.start()
                
        except Exception as e:
            print('exception server', e)
            # print('error connection')
            
    def signalFromClient(self, sig):
        print('signal recu du client TCPIP', sig)
        client_id = sig[0]
        client_adresse = sig[1]
        nameVisu = sig[2]
        
        if client_adresse == 0:  # Client déconnecté
            if client_id in self.clientList:
                del self.clientList[client_id]
                print(f'Client {client_id} removed from {client_adresse}')
            if client_id in self.client_widget:
                del self.client_widget[client_id]
        else:  # Nouveau client
            self.clientList[client_id] = client_adresse
            print(f'Client {client_id} added from {client_adresse}')
        
        # Émettre la liste mise à jour des clients
        self.signalServerTCPIPThread.emit(self.clientList.copy())
        print(f'Clients connectés: {len(self.clientList)}')

    def stopThread(self):
        self.isConnected = False
        print('clossing server')
        time.sleep(0.1)
        for client in self.listClient:
            client.stopThread()
        self.serversocket.close()
        time.sleep(0.1)                   
        print('stop server')
        time.sleep(0.1)


class CLIENTTHREAD(QtCore.QThread):
    '''client class 
    '''
    signalClientThread_TCPIP = QtCore.pyqtSignal(object)

    def __init__(self, client_socket, client_adresse, parent=None):
        super(CLIENTTHREAD, self).__init__()
        self.client_socket = client_socket
        
        # self.client_socket.settimeout(3)
        self.client_adresse = client_adresse
        self.parent = parent
        self.client_id = str(uuid.uuid4())
        self.stop = False
          
    def run(self):
        print('start new thread client TCPIP')
        # Émettre signal pour ajouter le client
        if self.parent:
            print('emit new client TCPIP')
            self.signalClientThread_TCPIP.emit([self.client_id, self.client_adresse, None])
        try: 
            while True:
                if self.stop is True:
                    break
                try:
                    data = self.client_socket.recv(1024)
                    msgReceived = data.decode()
                    if not msgReceived:
                        # print('pas de message')
                        self.signalClientThread_TCPIP.emit([self.client_id,0,0])
                        break
                    else: 
                            try:
                                msgsplit = msgReceived.split(',')
                                msgsplit = [msg.strip() for msg in msgsplit]
                                # print(msgReceived)
                                if len(msgsplit) == 1 :
                                    msgReceived = msgsplit[0]
                                    if msgReceived == 'numberShoot?':
                        
                                        number = str(self.parent.parent.old_value) # send the shoot nuber not the n+1
                                        # print('server number',number)
                                        self.client_socket.send(number.encode())
        
                                    elif msgReceived == 'idShoot?':
                                        numberId = str(self.parent.parent.old_value) + "@" + str(getattr(self.parent.parent, 'shotTime', '')) # numero du tir @ AAAAMMJJ_HHMMSS du trig
                                        self.client_socket.send(numberId.encode())

                            except:
                                print('error')
                                sendmsg = 'error'
                                traceback.print_exc()
                                self.client_socket.sendall(sendmsg.encode())

                except ConnectionResetError:
                    print('deconnection du client')
                    self.client_socket.close()
                    self.signalClientThread_TCPIP.emit([self.client_id,0,0])
                    break

        except Exception as e: 
            print('exception server',e)
            self.client_socket.close()
            self.signalClientThread_TCPIP.emit([self.client_id,0,0])

    def stopThread(self):
        self.stop = True 


if __name__ == '__main__':
    appli = QApplication(sys.argv)
    e = SERVERGUI()
    e.show()
    appli.exec_()