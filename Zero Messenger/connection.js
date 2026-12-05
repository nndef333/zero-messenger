// ===== ГЛОБАЛЬНЫЕ ПЕРЕМЕННЫЕ =====
let myId = null
let myPrivateKey = null
let ws = null
let selectedMessageId = null
let mediaRecorder = null
let audioChunks = []
let isRecording = false
let currentMessageId = null
let currentMessageElement = null

// ===== ПЕРЕМЕННЫЕ ДЛЯ ВИДЕОЗВОНКОВ =====
let localStream = null
let remoteStream = null
let peerConnection = null
let callWs = null
let isInCall = false
let currentCallId = null





// ===== ГИБРИДНОЕ E2E-ШИФРОВАНИЕ (AES-GCM + RSA-OAEP) =====
function bufToBase64(buf) {
    return btoa(String.fromCharCode(...new Uint8Array(buf)));
}

function base64ToBuf(b64) {
    const bin = atob(b64);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    return bytes.buffer;
}

async function importRsaPublicKey(pemB64) {
    const clean = pemB64.replace(/-----[^-]+-----/g, "").replace(/\s+/g, "");
    return await window.crypto.subtle.importKey(
        "spki",
        base64ToBuf(clean),
        { name: "RSA-OAEP", hash: "SHA-256" },
        false,
        ["encrypt"]
    );
}

async function importRsaPrivateKey(pemB64) {
    const clean = pemB64.replace(/-----[^-]+-----/g, "").replace(/\s+/g, "");
    return await window.crypto.subtle.importKey(
        "pkcs8",
        base64ToBuf(clean),
        { name: "RSA-OAEP", hash: "SHA-256" },
        false,
        ["decrypt"]
    );
}

async function encryptMessageForUser(toId, plainText) {
    try {
        const res = await fetch(`/public_key/${toId}`);
        const data = await res.json();
        if (!data.public_key) return plainText; // Если ключа нет, шлем как есть

        const pubKey = await importRsaPublicKey(data.public_key);
        const aesKey = await window.crypto.subtle.generateKey({ name: "AES-GCM", length: 256 }, true, ["encrypt"]);
        const iv = window.crypto.getRandomValues(new Uint8Array(12));

        const encoded = new TextEncoder().encode(plainText);
        const cipherText = await window.crypto.subtle.encrypt({ name: "AES-GCM", iv }, aesKey, encoded);

        const rawAes = await window.crypto.subtle.exportKey("raw", aesKey);
        const encryptedAes = await window.crypto.subtle.encrypt({ name: "RSA-OAEP" }, pubKey, rawAes);

        return `ENC|${bufToBase64(encryptedAes)}|${bufToBase64(iv)}|${bufToBase64(cipherText)}`;
    } catch (e) {
        console.warn("Ошибка шифрования, отправка без E2E:", e);
        return plainText;
    }
}

async function decryptIncomingMessage(text) {
    if (!text.startsWith("ENC|")) return text;
    try {
        const [, encAesB64, ivB64, cipherB64] = text.split("|");
        if (!myPrivateKey) return "🔒 [Зашифрованное сообщение — нет ключа]";

        const rawAes = await window.crypto.subtle.decrypt({ name: "RSA-OAEP" }, myPrivateKey, base64ToBuf(encAesB64));
        const aesKey = await window.crypto.subtle.importKey("raw", rawAes, { name: "AES-GCM" }, false, ["decrypt"]);

        const plainBuf = await window.crypto.subtle.decrypt(
            { name: "AES-GCM", iv: new Uint8Array(base64ToBuf(ivB64)) },
            aesKey,
            base64ToBuf(cipherB64)
        );
        return "🔒 " + new TextDecoder().decode(plainBuf);
    } catch (e) {
        return "🔒 [Не удалось расшифровать]";
    }
}




// ===== ФУНКЦИИ ДЛЯ ПРОФИЛЯ =====

async function loadProfile(userId) {
    const response = await fetch(`/profile/${userId}`)
    const profile = await response.json()
    

        const bannerDiv = document.getElementById("banner")
    if (bannerDiv) {
        if (profile.banner && profile.banner !== "") {
            bannerDiv.style.backgroundImage = `url('${profile.banner}')`
            bannerDiv.style.height = "150px"
        } else {
            bannerDiv.style.backgroundImage = "none"
            bannerDiv.style.height = "0px"
        }
    }
    
    const avatarDiv = document.getElementById("avatar")
    if (avatarDiv) {
        if (profile.avatar && profile.avatar !== "") {
            avatarDiv.style.backgroundImage = `url('${profile.avatar}')`
            avatarDiv.style.backgroundColor = "transparent"
            avatarDiv.innerText = ""
        } else {
            avatarDiv.style.backgroundImage = "none"
            avatarDiv.style.backgroundColor = "#ccc"
            avatarDiv.innerText = "?"
        }
    }
    
    const bioDiv = document.getElementById("bio")
    if (bioDiv) {
        if (profile.bio && profile.bio !== "") {
            bioDiv.innerHTML = `📝 ${profile.bio}`
        } else {
            bioDiv.innerHTML = "📝 Нет описания"
        }
    }
}


async function updateProfile(data) {
    const response = await fetch(`/profile/${myId}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(data)
    })
    if (response.ok) {
        await loadProfile(myId)
    }
}

function editBio() {
    const newBio = prompt("Введите описание профиля:", "")
    if (newBio !== null) {
        if (newBio.trim() === "") {
            updateProfile({ bio: null })
        } else {
            updateProfile({ bio: newBio })
        }
    }
}

function uploadAvatar() {
    const input = document.createElement("input")
    input.type = "file"
    input.accept = "image/*"
    input.onchange = async (e) => {
        const file = e.target.files[0]
        const formData = new FormData()
        formData.append("file", file)
        await fetch(`/upload_avatar/${myId}`, { method: "POST", body: formData })
        await loadProfile(myId)
    }
    input.click()
}

function uploadBanner() {
    const input = document.createElement("input")
    input.type = "file"
    input.accept = "image/*"
    input.onchange = async (e) => {
        const file = e.target.files[0]
        const formData = new FormData()
        formData.append("file", file)
        await fetch(`/upload_banner/${myId}`, { method: "POST", body: formData })
        await loadProfile(myId)
    }
    input.click()
}

function deleteAvatar() {
    if (confirm("Удалить аватарку?")) {
        fetch(`/delete_avatar/${myId}`, { method: "DELETE" })
            .then(() => loadProfile(myId))
    }
}

function deleteBanner() {
    if (confirm("Удалить баннер?")) {
        fetch(`/delete_banner/${myId}`, { method: "DELETE" })
            .then(() => loadProfile(myId))
    }
}

// ===== ФУНКЦИИ ДЛЯ ЧАТА =====

function generateUserId() {
    return crypto.randomUUID().slice(0, 8)
}

async function generateKeys() {
    const keyPair = await crypto.subtle.generateKey(
        {
            name: "RSA-OAEP",
            modulusLength: 2048,
            publicExponent: new Uint8Array([1, 0, 1]),
            hash: "SHA-256"
        },
        true,
        ["encrypt", "decrypt"]
    )
    return keyPair
}

async function exportPublicKey(key) {
    const exported = await crypto.subtle.exportKey("spki", key)
    return btoa(String.fromCharCode(...new Uint8Array(exported)))
}

async function exportPrivateKey(key) {
    const exported = await crypto.subtle.exportKey("jwk", key)
    return btoa(JSON.stringify(exported))
}

async function importPrivateKey(jwkBase64) {
    const jwk = JSON.parse(atob(jwkBase64))
    return await crypto.subtle.importKey(
        "jwk",
        jwk,
        {
            name: "RSA-OAEP",
            hash: "SHA-256"
        },
        true,
        ["decrypt"]
    )
}


async function register(userId, publicKeyStr) {
    await fetch("/register", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ user_id: userId, public_key: publicKeyStr })
    })
}

function addMessageToChat(fromId, text, replyTo = null, messageId = null) {
    const chat = document.getElementById("chat")
    const div = document.createElement("div")
    const msgId = messageId || Date.now()
    div.setAttribute("data-message-id", msgId)
    div.style.cursor = "pointer"
    div.onclick = () => setReplyTo(msgId, text, fromId)
    
    let prefix = fromId === myId ? "Вы" : fromId
    div.innerHTML = `<strong>${prefix}:</strong> ${text}`
    chat.appendChild(div)
    chat.scrollTop = chat.scrollHeight
}

function addReplyToChat(fromId, text, originalFrom, originalText) {
    const chat = document.getElementById("chat")
    const div = document.createElement("div")
    let prefix = fromId === myId ? "Вы" : fromId
    div.innerHTML = `
        <strong>${prefix}:</strong>
        <div style="border-left: 3px solid #4a90e2; padding-left: 10px; margin: 5px 0; background: #f0f0f0; font-size: 12px;">
            ⬆️ Ответ на сообщение от ${originalFrom}: "${originalText.slice(0, 50)}"
        </div>
        ${text}
    `
    chat.appendChild(div)
    chat.scrollTop = chat.scrollHeight
}

function addImageToChat(from, imageUrl) {
    const chat = document.getElementById("chat")
    const div = document.createElement("div")
    let prefix = from === myId ? "Вы" : from
    div.innerHTML = `<strong>${prefix}:</strong><br><img src="${imageUrl}" style="max-width: 200px; max-height: 200px; border-radius: 10px; margin-top: 5px;">`
    chat.appendChild(div)
    chat.scrollTop = chat.scrollHeight
}

function addFileToChat(from, fileUrl, fileName) {
    let icon = "📄"
    const ext = fileName.split(".").pop().toLowerCase()
    if (ext === "pdf") icon = "📕"
    else if (ext === "zip" || ext === "rar") icon = "🗜️"
    else if (ext === "mp3") icon = "🎵"
    else if (ext === "mp4") icon = "🎬"
    else if (ext === "doc" || ext === "docx") icon = "📘"
    
    const chat = document.getElementById("chat")
    const div = document.createElement("div")
    let prefix = from === myId ? "Вы" : from
    div.innerHTML = `
        <strong>${prefix}:</strong><br>
        <a href="${fileUrl}" download="${fileName}" style="display: inline-flex; align-items: center; gap: 8px; padding: 8px; background: #f0f0f0; border-radius: 8px; text-decoration: none; color: #000;">
            <span style="font-size: 24px;">${icon}</span>
            <span>${fileName}</span>
            <span style="font-size: 12px; color: #666;">⬇️ Скачать</span>
        </a>
    `
    chat.appendChild(div)
    chat.scrollTop = chat.scrollHeight
}

function addVoiceMessageToChat(from, filePath, duration) {
    const chat = document.getElementById("chat")
    const div = document.createElement("div")
    const minutes = Math.floor(duration / 60)
    const seconds = duration % 60
    const timeStr = `${minutes}:${seconds.toString().padStart(2, '0')}`
    let prefix = from === myId ? "Вы" : from
    
    div.innerHTML = `
        <strong>${prefix}:</strong>
        <div style="display: flex; align-items: center; gap: 10px; margin-top: 5px;">
            <audio controls style="height: 40px;">
                <source src="${filePath}" type="audio/ogg">
            </audio>
            <span style="font-size: 12px; color: #666;">${timeStr}</span>
        </div>
    `
    chat.appendChild(div)
    chat.scrollTop = chat.scrollHeight
}

function addSystemMessage(text) {
    const chat = document.getElementById("chat")
    const div = document.createElement("div")
    div.style.color = "gray"
    div.style.fontSize = "12px"
    div.style.margin = "5px"
    div.innerHTML = text
    chat.appendChild(div)
}

function removeMessageFromChat(messageId) {
    const element = document.querySelector(`[data-message-id="${messageId}"]`)
    if (element) element.remove()
}

function updateMessageInChat(messageId, newText, fromId) {
    const element = document.querySelector(`[data-message-id="${messageId}"]`)
    if (element) {
        let prefix = fromId === myId ? "Вы" : fromId
        element.innerHTML = `<strong>${prefix} (изменено):</strong> ${newText}`
    }
}

// ===== ОТВЕТ НА СООБЩЕНИЕ =====

function setReplyTo(messageId, messageText, fromId) {
    selectedMessageId = messageId
    const input = document.getElementById("messageInput")
    input.placeholder = `Ответ на сообщение от ${fromId}: "${messageText.slice(0, 30)}..."`
}

// ===== РЕАКЦИИ =====

function showReactionPicker(messageId, element) {
    currentMessageId = messageId
    currentMessageElement = element
    const picker = document.getElementById("reactionPicker")
    const rect = element.getBoundingClientRect()
    picker.style.display = "block"
    picker.style.top = `${rect.top - 40}px`
    picker.style.left = `${rect.left}px`
}

function hideReactionPicker() {
    document.getElementById("reactionPicker").style.display = "none"
    currentMessageId = null
    currentMessageElement = null
}

async function addReaction(reaction) {
    if (!currentMessageId) return
    await fetch(`/reaction/${currentMessageId}/${myId}?reaction=${reaction}`, { method: "POST" })
    hideReactionPicker()
}

async function removeReaction(messageId) {
    await fetch(`/reaction/${messageId}/${myId}`, { method: "DELETE" })
}

function updateReactionsDisplay(messageId, reactions) {
    const messageDiv = document.querySelector(`[data-message-id="${messageId}"]`)
    if (!messageDiv) return
    
    let reactionsDiv = messageDiv.querySelector(".reactions")
    if (!reactionsDiv) {
        reactionsDiv = document.createElement("div")
        reactionsDiv.className = "reactions"
        messageDiv.appendChild(reactionsDiv)
    }
    
    if (reactions.length === 0) {
        reactionsDiv.style.display = "none"
        reactionsDiv.innerHTML = ""
    } else {
        reactionsDiv.style.display = "flex"
        reactionsDiv.innerHTML = reactions.map(r =>
            `<span onclick="alert('Пользователи: ${r.users.join(', ')}')">
                ${r.reaction} ${r.count}
            </span>`
        ).join("")
    }
}

// ===== ПОИСК =====

async function searchMessages(word) {
    const response = await fetch(`/search/${myId}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ word, limit: 50 })
    })
    return await response.json()
}

function showSearchResults(results) {
    const chat = document.getElementById("chat")
    if (!window.originalChat) {
        window.originalChat = chat.innerHTML
    }
    chat.innerHTML = '<h3>Результаты поиска:</h3>'
    results.forEach(msg => {
        const div = document.createElement("div")
        div.style.backgroundColor = "#ffff99"
        div.style.padding = "5px"
        div.style.margin = "5px"
        div.innerHTML = `
            <strong>От: ${msg.from} → Кому: ${msg.to}</strong><br>
            📝 ${msg.text}<br>
            <small>🕐 ${msg.time}</small>
        `
        chat.appendChild(div)
    })
    const button = document.createElement("button")
    button.innerText = "Показать все сообщения"
    button.onclick = () => {
        if (window.originalChat) {
            chat.innerHTML = window.originalChat
            window.originalChat = null
        }
    }
    chat.appendChild(button)
}

function doSearch() {
    const word = prompt("Введите слово для поиска:")
    if (word?.trim()) {
        searchMessages(word.trim()).then(data => {
            if (data.count > 0) {
                showSearchResults(data.results)
            } else {
                alert("Ничего не найдено")
            }
        })
    }
}

// ===== ОТПРАВКА СООБЩЕНИЯ =====

async function sendMessage() {
    const toId = document.getElementById("toUserId").value
    const input = document.getElementById("messageInput")
    let text = input.value.trim()
    if (!toId || !text) return
    
    const encryptedText = await encryptMessageForUser(toId, text)
    
    if (selectedMessageId) {
        text = `REPLY:${selectedMessageId}:${encryptedText}`
        selectedMessageId = null
        input.placeholder = "Введите сообщение..."
    } else {
        text = encryptedText
    }
    
    ws.send(`${toId}: ${text}`)
    input.value = ""
}


// ===== ФАЙЛЫ (ИСПРАВЛЕНО ДЛЯ |) =====

async function sendFile() {
    const toId = document.getElementById("toUserId").value
    if (!toId) {
        alert("Введите ID получателя")
        return
    }
    const input = document.createElement("input")
    input.type = "file"
    input.onchange = async (e) => {
        const file = e.target.files[0]
        if (!file) return
        const formData = new FormData()
        formData.append("file", file)
        const response = await fetch(`/upload_chat_file/${myId}`, {
            method: "POST",
            body: formData
        })
        const data = await response.json()
        // Отправляем через | чтобы двоеточия в имени файла не ломали парсинг
        const isImageStr = data.is_image ? "true" : "false"
        ws.send(`FILE|${toId}|${data.url}|${data.name}|${isImageStr}`)
    }
    input.click()
}

// ===== ГОЛОСОВЫЕ СООБЩЕНИЯ (ИСПРАВЛЕНО ДЛЯ |) =====

async function startRecording() {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
    mediaRecorder = new MediaRecorder(stream)
    audioChunks = []
    
    mediaRecorder.ondataavailable = event => audioChunks.push(event.data)
    mediaRecorder.onstop = async () => {
        const audioBlob = new Blob(audioChunks, { type: 'audio/ogg' })
        const toId = document.getElementById("toUserId").value
        if (!toId) {
            alert("Введите ID получателя")
            return
        }
        const formData = new FormData()
        formData.append("file", audioBlob, "voice.ogg")
        const response = await fetch(`/upload_voice/${myId}`, {
            method: "POST",
            body: formData
        })
        const data = await response.json()
        // Отправляем через |
        ws.send(`VOICE|${toId}|${data.file_path}|${data.duration}`)
        stream.getTracks().forEach(track => track.stop())
    }
    
    mediaRecorder.start()
    isRecording = true
    document.getElementById("recordBtn").innerText = "⏹️ Остановить"
}

function stopRecording() {
    if (mediaRecorder && isRecording) {
        mediaRecorder.stop()
        isRecording = false
        document.getElementById("recordBtn").innerText = "🎙️ Записать"
    }
}

function toggleRecording() {
    isRecording ? stopRecording() : startRecording()
}

// ===== ВИДЕОЗВОНКИ (ИСПРАВЛЕНО!) =====

async function startCall() {
    const toId = document.getElementById("toUserId").value
    if (!toId) {
        alert("Введите ID получателя")
        return
    }
    currentCallId = `call_${myId}_${toId}_${Date.now()}`
    
    // Сначала уведомляем через основной сокет
    ws.send(`CALL|${toId}|${currentCallId}`)
    
    callWs = new WebSocket(`ws://localhost:8000/ws/call/${currentCallId}/${myId}`)
    callWs.onmessage = async (event) => {
        const data = JSON.parse(event.data)
        await handleCallSignal(data)
    }
    try {
        localStream = await navigator.mediaDevices.getUserMedia({ video: true, audio: true })
        document.getElementById("localVideo").srcObject = localStream
        document.getElementById("videoContainer").style.display = "block"
        await createPeerConnection()
        const offer = await peerConnection.createOffer()
        await peerConnection.setLocalDescription(offer)
        callWs.send(JSON.stringify({ type: "offer", to: toId, from: myId, sdp: offer }))
        isInCall = true
        document.getElementById("callStatus").innerText = "📞 Звоним..."
    } catch (error) {
        console.error("Ошибка доступа к камере:", error)
        alert("Нет доступа к камере или микрофону")
    }
}

async function acceptCall(callId, fromId) {
    currentCallId = callId
    callWs = new WebSocket(`ws://localhost:8000/ws/call/${callId}/${myId}`)
    callWs.onmessage = async (event) => {
        const data = JSON.parse(event.data)
        await handleCallSignal(data)
    }
    try {
        localStream = await navigator.mediaDevices.getUserMedia({ video: true, audio: true })
        document.getElementById("localVideo").srcObject = localStream
        document.getElementById("videoContainer").style.display = "block"
        await createPeerConnection()
        isInCall = true
        document.getElementById("callStatus").innerText = "📞 В звонке..."
    } catch (error) {
        console.error("Ошибка доступа к камере:", error)
        alert("Нет доступа к камере или микрофону")
    }
}

async function createPeerConnection() {
    const configuration = {
        iceServers: [
            { urls: "stun:stun.l.google.com:19302" },
            { urls: "stun:stun1.l.google.com:19302" }
        ]
    }
    peerConnection = new RTCPeerConnection(configuration)
    localStream.getTracks().forEach(track => peerConnection.addTrack(track, localStream))
    peerConnection.ontrack = (event) => {
        if (!remoteStream) {
            remoteStream = new MediaStream()
            document.getElementById("remoteVideo").srcObject = remoteStream
        }
        remoteStream.addTrack(event.track)
    }
    peerConnection.onicecandidate = (event) => {
        if (event.candidate) {
            callWs.send(JSON.stringify({ type: "ice_candidate", candidate: event.candidate }))
        }
    }
    peerConnection.onconnectionstatechange = () => {
        if (peerConnection.connectionState === "disconnected") hangUp()
    }
}

async function handleCallSignal(data) {
    if (data.type === "offer") {
        await peerConnection.setRemoteDescription(new RTCSessionDescription(data.sdp))
        const answer = await peerConnection.createAnswer()
        await peerConnection.setLocalDescription(answer)
        callWs.send(JSON.stringify({ type: "answer", sdp: answer }))
        document.getElementById("callStatus").innerText = "📞 В звонке..."
    } else if (data.type === "answer") {
        await peerConnection.setRemoteDescription(new RTCSessionDescription(data.sdp))
        document.getElementById("callStatus").innerText = "📞 В звонке..."
    } else if (data.type === "ice_candidate") {
        if (peerConnection) {
            await peerConnection.addIceCandidate(new RTCIceCandidate(data.candidate))
        }
    }
}

function hangUp() {
    if (peerConnection) { peerConnection.close(); peerConnection = null }
    if (localStream) { localStream.getTracks().forEach(track => track.stop()); localStream = null }
    if (remoteStream) { remoteStream = null }
    if (callWs) { callWs.close(); callWs = null }
    document.getElementById("videoContainer").style.display = "none"
    document.getElementById("localVideo").srcObject = null
    document.getElementById("remoteVideo").srcObject = null
    document.getElementById("callStatus").innerText = ""
    isInCall = false
    currentCallId = null
}

window.addEventListener("beforeunload", () => { if (isInCall) hangUp() })

// ===== ЭКСПОРТ ИСТОРИИ =====

async function exportHistory(format) {
    try {
        const response = await fetch(`/export/${myId}/${format}`)
        if (!response.ok) throw new Error("Ошибка экспорта")
        const blob = await response.blob()
        const url = URL.createObjectURL(blob)
        const a = document.createElement("a")
        a.href = url
        a.download = `history_${myId}.${format}`
        document.body.appendChild(a)
        a.click()
        document.body.removeChild(a)
        URL.revokeObjectURL(url)
        alert("✅ История успешно экспортирована!")
    } catch (error) {
        console.error("Ошибка экспорта:", error)
        alert("❌ Не удалось экспортировать историю")
    }
}

// ===== ЧЁРНЫЙ СПИСОК =====

async function blockUser(userId) {
    if (!confirm(`Заблокировать пользователя ${userId}?`)) return
    try {
        const response = await fetch(`/block/${myId}/${userId}`, { method: "POST" })
        const data = await response.json()
        alert(data.ok ? "✅ Пользователь заблокирован" : "⚠️ " + data.message)
    } catch (error) {
        alert("❌ Ошибка блокировки")
    }
}

async function unblockUser(userId) {
    if (!confirm(`Разблокировать пользователя ${userId}?`)) return
    try {
        const response = await fetch(`/block/${myId}/${userId}`, { method: "DELETE" })
        const data = await response.json()
        if (data.ok) alert("✅ Пользователь разблокирован")
    } catch (error) {
        alert("❌ Ошибка разблокировки")
    }
}

async function getBlocked() {
    try {
        const response = await fetch(`/blocked/${myId}`)
        const data = await response.json()
        if (data.blocked.length === 0) {
            alert("📋 Черный список пуст")
        } else {
            alert(`📋 Заблокированные пользователи: ${data.blocked.join(", ")}`)
        }
    } catch (error) {
        alert("❌ Ошибка получения черного списка")
    }
}

// ===== НАСТРОЙКИ ЧАТА (автоудаление) =====

async function saveChatSettings() {
    const otherId = document.getElementById("toUserId").value
    const deleteTime = parseFloat(document.getElementById("deleteTimeSelect").value)
    if (!otherId) {
        alert("Введите ID пользователя")
        return
    }
    await fetch(`/chat/settings/${myId}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ user_id: otherId, delete_time_messages: deleteTime })
    })
    alert("✅ Настройки сохранены!")
}

async function loadChatSettings(otherId) {
    const response = await fetch(`/chat/settings/${myId}/${otherId}`)
    const data = await response.json()
    document.getElementById("deleteTimeSelect").value = data.delete_time_messages || 0
}



// ===== ОЧИСТКА ИСТОРИИ =====

async function clearPrivateHistory(otherUserId) {
    if (confirm(`Удалить всю переписку с пользователем ${otherUserId}?`)) {
        const response = await fetch(`/history/private/${myId}/${otherUserId}`, { method: "DELETE" })
        const result = await response.json()
        alert(`Удалено ${result.deleted} сообщений`)
        document.getElementById("chat").innerHTML = ""
    }
}

async function clearGroupHistory(groupId) {
    if (confirm(`Очистить всю историю в группе?`)) {
        const response = await fetch(`/history/group/${groupId}/${myId}`, { method: "DELETE" })
        const result = await response.json()
        if (result.error) {
            alert(result.error)
        } else {
            alert(`Удалено ${result.deleted} сообщений`)
            document.getElementById("chat").innerHTML = ""
        }
    }
}

// ===== ЗАПУСК ПРИ ЗАГРУЗКЕ =====

window.onload = async () => {
    const savedId = localStorage.getItem("user_id")
    const savedKey = localStorage.getItem("private_key")
    
    if (savedId && savedKey) {
        myId = savedId
        myPrivateKey = await importPrivateKey(savedKey)
    } else {
        myId = generateUserId()
        const keys = await generateKeys()
        const publicKeyStr = await exportPublicKey(keys.publicKey)
        const privateKeyStr = await exportPrivateKey(keys.privateKey)
        localStorage.setItem("user_id", myId)
        localStorage.setItem("private_key", privateKeyStr)
        myPrivateKey = keys.privateKey
        await register(myId, publicKeyStr)
    }
    const myIdEl = document.getElementById("myId")
    if (myIdEl) myIdEl.innerText = myId
    console.log("🔑 ВАШ ID:", myId)

    document.getElementById("toUserId")?.addEventListener("change", (e) => {
        if (e.target.value) {
            loadChatSettings(e.target.value)
        }
    })
    await loadProfile(myId)

    await loadProfile(myId)
    
    // WebSocket теперь принимает myId как строку
    ws = new WebSocket(`ws://localhost:8000/ws/${myId}`)
    
    ws.onmessage = async (event) => {
        const data = event.data
                // === ИСТОРИЯ ===
        if (data.startsWith("HISTORY:")) {
            const history = JSON.parse(data.substring(8))
            for (const msg of history) {
                const readableText = await decryptIncomingMessage(msg.text)
                addMessageToChat(msg.from, readableText, null, msg.id)
            }
        }
        // === ОБЫЧНОЕ СООБЩЕНИЕ (теперь с message_id) ===
        else if (data.startsWith("MSG:")) {
            const parts = data.split(":", 4)
            if (parts.length >= 4) {
                const fromId = parts[1]
                const messageId = parseInt(parts[2])
                const readableText = await decryptIncomingMessage(parts[3])
                addMessageToChat(fromId, readableText, null, messageId)
            }
        }

        // === ОТВЕТ ===
        else if (data.startsWith("REPLY_MSG:")) {
            const parts = data.split(":", 4)
            const fromId = parts[1]
            const replyToId = parseInt(parts[2])
            const text = parts[3]
            const response = await fetch(`/message/${replyToId}`)
            const original = await response.json()
            addReplyToChat(fromId, text, original.from_id, original.message)
        }
        // === РЕДАКТИРОВАНИЕ ===
        else if (data.startsWith("EDIT:")) {
            const parts = data.split(":", 4)
            if (parts.length >= 4) {
                updateMessageInChat(parseInt(parts[1]), parts[2], parts[3])
            }
        }
        else if (data.startsWith("EDITED:")) {
            const parts = data.split(":", 3)
            if (parts.length >= 3) {
                updateMessageInChat(parseInt(parts[1]), parts[2], myId)
            }
        }
        // === УДАЛЕНИЕ ===
        else if (data.startsWith("DELETE:")) {
            const parts = data.split(":", 3)
            if (parts.length >= 3) {
                removeMessageFromChat(parseInt(parts[1]))
                addSystemMessage(`Сообщение удалено пользователем ${parts[2]}`)
            }
        }
        else if (data.startsWith("DELETED:")) {
            removeMessageFromChat(parseInt(data.split(":")[1]))
            addSystemMessage("Вы удалили сообщение")
        }
        // === ФАЙЛЫ (теперь через |) ===
        else if (data.startsWith("FILE|")) {
            const parts = data.split("|", 5)
            const fromId = parts[1]
            const fileUrl = parts[2]
            const fileName = parts[3]
            const isImage = parts[4] === "true"
            isImage ? addImageToChat(fromId, fileUrl) : addFileToChat(fromId, fileUrl, fileName)
        }
        else if (data.startsWith("FILE_SENT|")) {
            const parts = data.split("|", 5)
            const messageId = parseInt(parts[1])
            const fileUrl = parts[2]
            const fileName = parts[3]
            const isImage = parts[4] === "true"
            const div = isImage ? addImageToChat(myId, fileUrl) : addFileToChat(myId, fileUrl, fileName)
        }
        // === ГОЛОСОВЫЕ (теперь через |) ===
        else if (data.startsWith("VOICE|")) {
            const parts = data.split("|", 4)
            addVoiceMessageToChat(parts[1], parts[2], parseInt(parts[3]))
        }
        else if (data.startsWith("VOICE_SENT|")) {
            const parts = data.split("|", 4)
            addVoiceMessageToChat(myId, parts[2], parseInt(parts[3]))
        }
        // === РЕАКЦИИ ===
        else if (data.startsWith("REACTION_UPDATE:")) {
            const parts = data.split(":", 2)
            updateReactionsDisplay(parseInt(parts[1]), JSON.parse(parts[2]))
        }
        // === ВИДЕОЗВОНКИ (теперь через |) ===
        else if (data.startsWith("CALL|")) {
            const parts = data.split("|", 3)
            if (confirm(`📹 Входящий видеозвонок от пользователя ${parts[1]}. Ответить?`)) {
                acceptCall(parts[2], parts[1])
            } else {
                ws.send(`CALL_REJECT|${parts[1]}`)
            }
        }
        else if (data.startsWith("CALL_REJECTED")) {
            alert("Звонок отклонён")
        }
        // === ОШИБКИ ===
        else if (data.startsWith("ERROR:")) {
            const errorMsg = data.substring(6)
            alert("⚠️ " + errorMsg)
            document.getElementById("messageInput").placeholder = errorMsg
            setTimeout(() => {
                document.getElementById("messageInput").placeholder = "Введите сообщение..."
            }, 3000)
        }
        // === СТАТУС ПЕЧАТАНИЯ ===
        else if (data.startsWith("TYPING:")) {
            document.getElementById("typingIndicator").innerText = `🔵 Пользователь ${data.split(":")[1]} печатает...`
        }
        else if (data === "TYPING_STOP") {
            document.getElementById("typingIndicator").innerText = ""
        }
        // === ПРОЧЕЕ ===
        else {
            addSystemMessage(data)
        }
    }
}


