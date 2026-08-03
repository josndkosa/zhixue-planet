type MessageHandler = (data: any) => void
type ErrorHandler = (error: Event) => void
type CloseHandler = () => void

export class WebSocketService {
  private ws: WebSocket | null = null
  private userId: number
  private token: string
  private messageHandlers: MessageHandler[] = []
  private errorHandlers: ErrorHandler[] = []
  private closeHandlers: CloseHandler[] = []
  private reconnectAttempts = 0
  private maxReconnectAttempts = 5

  constructor(userId: number, token: string) {
    this.userId = userId
    this.token = token
  }

  connect() {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const wsUrl = `${protocol}//${window.location.host}/api/chat/ws?token=${encodeURIComponent(this.token)}`

    this.ws = new WebSocket(wsUrl)

    this.ws.onopen = () => {
      console.log('WebSocket连接已建立')
      this.reconnectAttempts = 0
    }

    this.ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data)
        this.messageHandlers.forEach(handler => handler(data))
      } catch (error) {
        console.error('解析消息失败:', error)
      }
    }

    this.ws.onerror = (error) => {
      console.error('WebSocket错误:', error)
      this.errorHandlers.forEach(handler => handler(error))
    }

    this.ws.onclose = () => {
      console.log('WebSocket连接已关闭')
      this.closeHandlers.forEach(handler => handler())
      this.tryReconnect()
    }
  }

  private tryReconnect() {
    if (this.reconnectAttempts < this.maxReconnectAttempts) {
      this.reconnectAttempts++
      console.log(`尝试重连 (${this.reconnectAttempts}/${this.maxReconnectAttempts})...`)
      setTimeout(() => this.connect(), 2000 * this.reconnectAttempts)
    }
  }

  send(message: any) {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(message))
    } else {
      console.error('WebSocket未连接')
    }
  }

  onMessage(handler: MessageHandler) {
    this.messageHandlers.push(handler)
    return () => {
      this.messageHandlers = this.messageHandlers.filter(h => h !== handler)
    }
  }

  onError(handler: ErrorHandler) {
    this.errorHandlers.push(handler)
    return () => {
      this.errorHandlers = this.errorHandlers.filter(h => h !== handler)
    }
  }

  onClose(handler: CloseHandler) {
    this.closeHandlers.push(handler)
    return () => {
      this.closeHandlers = this.closeHandlers.filter(h => h !== handler)
    }
  }

  disconnect() {
    if (this.ws) {
      this.ws.close()
      this.ws = null
    }
  }
}

// 创建WebSocket单例
let wsInstance: WebSocketService | null = null

export const getWebSocket = (userId: number, token: string): WebSocketService => {
  if (!wsInstance || wsInstance['userId'] !== userId) {
    wsInstance = new WebSocketService(userId, token)
  }
  return wsInstance
}
