/* USER CODE BEGIN Header */
/**
  ******************************************************************************
  * @file           : main.h
  * @brief          : Header for main.c file.
  *                   This file contains the common defines of the application.
  ******************************************************************************
  * @attention
  *
  * Copyright (c) 2026 STMicroelectronics.
  * All rights reserved.
  *
  * This software is licensed under terms that can be found in the LICENSE file
  * in the root directory of this software component.
  * If no LICENSE file comes with this software, it is provided AS-IS.
  *
  ******************************************************************************
  */
/* USER CODE END Header */

/* Define to prevent recursive inclusion -------------------------------------*/
#ifndef __MAIN_H
#define __MAIN_H

#ifdef __cplusplus
extern "C" {
#endif

/* Includes ------------------------------------------------------------------*/
#include "stm32f1xx_hal.h"

/* Private includes ----------------------------------------------------------*/
/* USER CODE BEGIN Includes */

/* USER CODE END Includes */

/* Exported types ------------------------------------------------------------*/
/* USER CODE BEGIN ET */

/* USER CODE END ET */

/* Exported constants --------------------------------------------------------*/
/* USER CODE BEGIN EC */

/* USER CODE END EC */

/* Exported macro ------------------------------------------------------------*/
/* USER CODE BEGIN EM */

/* USER CODE END EM */

/* Exported functions prototypes ---------------------------------------------*/
void Error_Handler(void);

/* USER CODE BEGIN EFP */

/* USER CODE END EFP */

/* Private defines -----------------------------------------------------------*/
#define ULTRA_ECHO_Pin GPIO_PIN_2
#define ULTRA_ECHO_GPIO_Port GPIOA
#define ULTRA_TRIG_Pin GPIO_PIN_0
#define ULTRA_TRIG_GPIO_Port GPIOB
#define W25Q64_CS_Pin GPIO_PIN_12
#define W25Q64_CS_GPIO_Port GPIOB
#define DJ6_Pin GPIO_PIN_8
#define DJ6_GPIO_Port GPIOA
#define PS2_CLK_Pin GPIO_PIN_12
#define PS2_CLK_GPIO_Port GPIOA
#define PS2_ATT_Pin GPIO_PIN_13
#define PS2_ATT_GPIO_Port GPIOA
#define PS2_CMD_Pin GPIO_PIN_14
#define PS2_CMD_GPIO_Port GPIOA
#define PS2_DAT_Pin GPIO_PIN_15
#define PS2_DAT_GPIO_Port GPIOA
#define DJ0_Pin GPIO_PIN_3
#define DJ0_GPIO_Port GPIOB
#define DJ5_Pin GPIO_PIN_4
#define DJ5_GPIO_Port GPIOB
#define BEEP_Pin GPIO_PIN_5
#define BEEP_GPIO_Port GPIOB
#define DJ3_Pin GPIO_PIN_6
#define DJ3_GPIO_Port GPIOB
#define DJ4_Pin GPIO_PIN_7
#define DJ4_GPIO_Port GPIOB
#define DJ1_Pin GPIO_PIN_8
#define DJ1_GPIO_Port GPIOB
#define DJ2_Pin GPIO_PIN_9
#define DJ2_GPIO_Port GPIOB

/* USER CODE BEGIN Private defines */

/* USER CODE END Private defines */

#ifdef __cplusplus
}
#endif

#endif /* __MAIN_H */
