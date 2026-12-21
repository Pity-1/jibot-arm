/* 只在主机回归测试中代替 Core/Inc/main.h，不参与 Keil 编译。 */
#pragma once
#include <stdint.h>

typedef struct { int SR, DR; } MockUart;
typedef struct { MockUart *Instance; } UART_HandleTypeDef;
typedef struct { int Instance; } TIM_HandleTypeDef;
typedef struct { int Instance; } SPI_HandleTypeDef;
typedef struct { int Pin, Mode, Pull, Speed; } GPIO_InitTypeDef;
typedef struct { int Instance; struct { int Prescaler, Reload; } Init; } IWDG_HandleTypeDef;

extern MockUart us1, us3;
#define USART1 (&us1)
#define USART3 (&us3)
#define USART_SR_ORE  1
#define USART_SR_NE   2
#define USART_SR_RXNE 4
#define USART_SR_FE   8
#define USART_SR_PE   16
#define TIM2 2
#define IWDG 1
#define IWDG_PRESCALER_256 256
#define GPIOB 0
#define GPIO_PIN_5  5
#define GPIO_PIN_12 12
#define GPIO_PIN_13 13
#define GPIO_PIN_SET   1
#define GPIO_PIN_RESET 0
#define GPIO_MODE_AF_PP     0
#define GPIO_MODE_OUTPUT_PP 1
#define GPIO_NOPULL 0
#define GPIO_SPEED_FREQ_HIGH 1
#define HAL_OK 0

#define __HAL_TIM_SET_AUTORELOAD(...) ((void)0)
#define __HAL_TIM_SET_COUNTER(...)    ((void)0)
#define HAL_TIM_Base_Start_IT(...)    ((void)0)
#define __HAL_TIM_DISABLE_IT(...)     ((void)0)
#define __HAL_TIM_ENABLE_IT(...)      ((void)0)
#define __HAL_UART_ENABLE_IT(...)     ((void)0)
#define __HAL_UART_DISABLE_IT(...)    ((void)0)
#define HAL_IWDG_Init(...)            ((void)0)
#define HAL_IWDG_Refresh(...)         ((void)0)
#define HAL_GPIO_Init(port, gpio)     ((void)(gpio))
#define __HAL_SPI_ENABLE(...)         ((void)0)
#define __HAL_SPI_DISABLE(...)        ((void)0)
#define __set_FAULTMASK(...)          ((void)0)
#define NVIC_SystemReset()            ((void)0)

void HAL_UART_Transmit(UART_HandleTypeDef *port, uint8_t *data, uint16_t len, int timeout);
void HAL_GPIO_WritePin(int port, int pin, int value);
int HAL_SPI_TransmitReceive(SPI_HandleTypeDef *dev, uint8_t *tx, uint8_t *rx, int len, int timeout);
