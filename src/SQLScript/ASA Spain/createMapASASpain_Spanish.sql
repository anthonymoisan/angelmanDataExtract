CREATE TABLE T_MapASASpain_Spanish (
    id INT PRIMARY KEY AUTO_INCREMENT,
    indexation INT NOT NULL UNIQUE,
    sexo VARBINARY(512) NOT NULL,
    genotipo VARBINARY(512) NOT NULL,
    ciudad VARBINARY(512) NOT NULL,
    provincia VARBINARY(512) NOT NULL,
    region VARBINARY(512) NOT NULL,
    postalCode VARBINARY(64) NULL,
    status1 VARCHAR(2) NOT NULL,
    state_code VARBINARY(512) NOT NULL, 
    latitude DECIMAL(9,6) NULL,
    longitude DECIMAL(9,6) NULL,
    edad VARBINARY(64) NOT NULL,
    groupEdad VARBINARY(512) NOT NULL,
    technicalKey VARBINARY(512) NOT NULL
);
